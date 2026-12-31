-- Solo para una base creada con la version anterior de esquema.sql (6 intenciones).
-- Permite usar 'paraguas' y 'ropa' en intencion_correcta al revisar frases.
-- Postgres nombra la restriccion en linea como <tabla>_<columna>_check.
alter table public.frases drop constraint if exists frases_intencion_correcta_check;
alter table public.frases add constraint frases_intencion_correcta_check
  check (intencion_correcta in
    ('saludo', 'despedida', 'clima_actual', 'pronostico', 'paraguas', 'ropa', 'ayuda', 'otro'));
