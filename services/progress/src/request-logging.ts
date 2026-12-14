import { Injectable, Logger, OnModuleDestroy } from '@nestjs/common';
import * as amqp from 'amqplib';
import type { ChannelModel, ConfirmChannel } from 'amqplib';
import { Settings } from './settings.js';

type LogType = 'INFO' | 'WARN' | 'ERROR';

type LogEntry = {
  timestamp: string;
  type: LogType;
  url: string;
  correlationId: string;
  application: 'progress';
  message: string;
};

@Injectable()
export class RequestLogger implements OnModuleDestroy {
  private readonly logger = new Logger('Progress');
  private readonly pending: LogEntry[] = [];
  private connection?: ChannelModel;
  private channel?: ConfirmChannel;
  private connecting?: Promise<ConfirmChannel>;
  private retryTimer?: NodeJS.Timeout;
  private sending = false;
  private stopping = false;

  constructor(private readonly settings: Settings) {}

  write(entry: Omit<LogEntry, 'timestamp' | 'application'>) {
    const now = new Date();
    const log: LogEntry = {
      ...entry,
      timestamp: now.toISOString(),
      application: 'progress',
    };
    const consoleTime = now.toISOString().replace('T', ' ').replace('Z', '').replace('.', ',');
    console.log(
      `${consoleTime} ${log.type} ${log.url} Correlation: ${log.correlationId} ` +
      `[progress] - ${log.message}`,
    );

    if (!this.settings.rabbitUrl) return;
    if (this.pending.length === 1000) {
      this.pending.shift();
      this.logger.warn('Log buffer is full; dropping its oldest entry');
    }
    this.pending.push(log);
    void this.flush();
  }

  async onModuleDestroy() {
    this.stopping = true;
    if (this.retryTimer) clearTimeout(this.retryTimer);
    await this.channel?.close().catch(() => undefined);
    await this.connection?.close().catch(() => undefined);
  }

  private async flush() {
    if (this.sending || this.stopping || this.pending.length === 0) return;
    this.sending = true;

    try {
      const channel = await this.getChannel();
      while (this.pending.length > 0 && !this.stopping) {
        const log = this.pending[0];
        await new Promise<void>((resolve, reject) => {
          channel.publish(
            'fittrack.logs', 'log', Buffer.from(JSON.stringify(log)),
            { persistent: true, contentType: 'application/json' },
            (error) => error ? reject(error) : resolve(),
          );
        });
        this.pending.shift();
      }
    } catch {
      this.logger.warn('RabbitMQ is unavailable; will retry sending logs');
      await this.resetConnection();
      this.scheduleRetry();
    } finally {
      this.sending = false;
    }
  }

  private getChannel(): Promise<ConfirmChannel> {
    if (this.channel) return Promise.resolve(this.channel);
    if (this.connecting) return this.connecting;

    this.connecting = (async () => {
      const connection = await amqp.connect(this.settings.rabbitUrl);
      connection.on('error', () => undefined);
      connection.on('close', () => {
        this.connection = undefined;
        this.channel = undefined;
        if (this.pending.length > 0) this.scheduleRetry();
      });
      this.connection = connection;

      const channel = await connection.createConfirmChannel();
      channel.on('close', () => { this.channel = undefined; });
      this.channel = channel;
      return channel;
    })().finally(() => { this.connecting = undefined; });
    return this.connecting;
  }

  private async resetConnection() {
    const channel = this.channel;
    const connection = this.connection;
    this.channel = undefined;
    this.connection = undefined;
    await channel?.close().catch(() => undefined);
    await connection?.close().catch(() => undefined);
  }

  private scheduleRetry() {
    if (this.retryTimer || this.stopping) return;
    this.retryTimer = setTimeout(() => {
      this.retryTimer = undefined;
      void this.flush();
    }, 2000);
    this.retryTimer.unref();
  }
}
