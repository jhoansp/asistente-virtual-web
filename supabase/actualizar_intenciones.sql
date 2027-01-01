-- Para una base creada con una version anterior de esquema.sql.
-- Actualiza la lista de intenciones que acepta intencion_correcta al revisar
-- frases. Se puede ejecutar varias veces; hay que volver a correrlo cada vez
-- que el modelo tenga intenciones nuevas.
-- Postgres nombra la restriccion en linea como <tabla>_<columna>_check.
alter table public.frases drop constraint if exists frases_intencion_correcta_check;
alter table public.frases add constraint frases_intencion_correcta_check
  check (intencion_correcta in
    ('saludo', 'despedida', 'clima_actual', 'pronostico', 'paraguas', 'ropa',
     'vuelo', 'taxi', 'transporte', 'contabilidad', 'anime', 'deportes', 'bolsa', 'compras', 'ayuda', 'otro'));
