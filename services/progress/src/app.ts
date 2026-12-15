import 'reflect-metadata';
import { Module, NestApplicationOptions, ValidationPipe } from '@nestjs/common';
import { NestFactory } from '@nestjs/core';
import { DocumentBuilder, SwaggerModule } from '@nestjs/swagger';
import { randomUUID } from 'node:crypto';
import { STATUS_CODES } from 'node:http';
import type { IncomingHttpHeaders } from 'node:http';
import { performance } from 'node:perf_hooks';
import { InternalGuard, JwtGuard } from './auth.js';
import { Database } from './database.js';
import { InternalProgressController, ProgressController } from './progress.controller.js';
import { ProgressService } from './progress.service.js';
import { RequestLogger } from './request-logging.js';
import { Settings } from './settings.js';

type ProgressRequest = {
  headers: IncomingHttpHeaders;
  protocol: string;
  originalUrl: string;
  method: string;
  get(name: string): string | undefined;
};

type ProgressResponse = {
  statusCode: number;
  setHeader(name: string, value: string): void;
  on(event: 'finish', listener: () => void): void;
};

@Module({
  controllers: [ProgressController, InternalProgressController],
  providers: [Settings, Database, ProgressService, RequestLogger, JwtGuard, InternalGuard],
})
class ProgressModule {}

export async function createApp(options: NestApplicationOptions = {}) {
  const app = await NestFactory.create(ProgressModule, { abortOnError: false, ...options });
  app.useGlobalPipes(new ValidationPipe({ transform: true, whitelist: true, forbidNonWhitelisted: true }));

  const requestLogger = app.get(RequestLogger);
  app.use((request: ProgressRequest, response: ProgressResponse, next: () => void) => {
    const suppliedId = request.get('X-Correlation-Id') ?? '';
    const correlationId = /^[A-Za-z0-9-]{1,64}$/.test(suppliedId) ? suppliedId : randomUUID();
    request.headers['x-correlation-id'] = correlationId;
    response.setHeader('X-Correlation-Id', correlationId);
    const started = performance.now();

    response.on('finish', () => {
      const status = response.statusCode;
      const type = status >= 500 ? 'ERROR' : status >= 400 ? 'WARN' : 'INFO';
      const message = `${request.method} ${status} (${Math.round(performance.now() - started)} ms)` +
        (status >= 400 ? ` ${STATUS_CODES[status] ?? 'Request failed'}` : '');
      requestLogger.write({
        type,
        url: `${request.protocol}://${request.get('host')}${request.originalUrl}`,
        correlationId,
        message,
      });
    });

    next();
  });

  const config = new DocumentBuilder()
    .setTitle('FitTrack Progress')
    .setVersion('1.0')
    .addBearerAuth()
    .addApiKey({ type: 'apiKey', in: 'header', name: 'X-Service-Token' }, 'service-token')
    .build();
  SwaggerModule.setup('docs', app, () => SwaggerModule.createDocument(app, config), {
    jsonDocumentUrl: '/openapi.json',
    raw: ['json'],
  });
  return app;
}
