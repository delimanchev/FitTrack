-- Starter catalog so a fresh installation already has exercises to pick.
-- MET values follow the Compendium of Physical Activities.
INSERT INTO muscle_groups (name) VALUES
    ('Prsi'), ('Hrbet'), ('Noge'), ('Ramena'), ('Roke'), ('Trup'), ('Kardio');

INSERT INTO exercises (name, description, muscle_group_id, met)
SELECT v.name, v.description, g.id, v.met
FROM (VALUES
    ('Potisk s klopi', 'Potisk droga z ravne klopi.', 'Prsi', 5.0),
    ('Sklece', 'Sklece na tleh s telesno težo.', 'Prsi', 3.8),
    ('Zgibi', 'Zgibi na drogu z nadprijemom.', 'Hrbet', 8.0),
    ('Veslanje z ročko', 'Enoročno veslanje z ročko ob klopi.', 'Hrbet', 5.0),
    ('Počep', 'Počep z drogom na ramenih.', 'Noge', 5.0),
    ('Mrtvi dvig', 'Dvig droga s tal do pokončne drže.', 'Noge', 6.0),
    ('Potisk nad glavo', 'Stoječi potisk droga nad glavo.', 'Ramena', 5.0),
    ('Upogib s ročkama', 'Upogib komolcev z ročkama.', 'Roke', 3.5),
    ('Deska', 'Statična opora na podlahteh.', 'Trup', 3.8),
    ('Tek', 'Tek z zmerno hitrostjo, približno 10 km/h.', 'Kardio', 9.8),
    ('Kolesarjenje', 'Kolesarjenje z zmerno intenzivnostjo.', 'Kardio', 7.5)
) AS v (name, description, muscle_group, met)
JOIN muscle_groups g ON g.name = v.muscle_group;
