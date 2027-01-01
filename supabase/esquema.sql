-- Esquema de Supabase para el reentrenamiento del asistente.
-- Ejecutar una vez en Supabase: SQL Editor > New query > pegar y Run.
--
-- Flujo:
--   1. La pagina web inserta frases (poca confianza o votadas por el usuario).
--   2. Una persona las revisa en Table Editor: llena intencion_correcta y marca revisada.
--   3. La GitHub Action descarga solo las revisadas y reentrena.

create table if not exists public.frases (
  id                  bigint generated always as identity primary key,
  texto               text        not null check (char_length(texto) between 1 and 200),
  intencion_predicha  text        not null,
  confianza           real        not null check (confianza between 0 and 1),
  -- 1 = el usuario dijo que la respuesta fue correcta, -1 = incorrecta, null = no voto
  voto                smallint    check (voto in (-1, 1)),
  -- Lo llena quien revisa; debe ser una de las intenciones del modelo
  intencion_correcta  text        check (intencion_correcta in
                        ('saludo', 'despedida', 'clima_actual', 'pronostico', 'paraguas', 'ropa',
                         'vuelo', 'taxi', 'transporte', 'contabilidad', 'anime', 'deportes', 'bolsa', 'compras', 'ayuda', 'otro')),
  revisada            boolean     not null default false,
  creada              timestamptz not null default now()
);

-- Seguridad a nivel de fila: sin politicas, nadie con la clave publica puede hacer nada
alter table public.frases enable row level security;

-- La clave publica (rol anon) SOLO puede insertar frases sin revisar.
-- No hay politicas de select, update ni delete: la pagina no puede leer ni cambiar nada.
drop policy if exists "la web solo inserta frases sin revisar" on public.frases;
create policy "la web solo inserta frases sin revisar"
  on public.frases for insert to anon
  with check (revisada = false and intencion_correcta is null);

-- Permisos explicitos: funcionan aunque el proyecto tenga desactivado
-- "Grant API access to new tables automatically".
grant usage on schema public to anon, service_role;

-- Rol anon (clave publica de la web): solo insert y solo en estas columnas
revoke all on public.frases from anon;
grant insert (texto, intencion_predicha, confianza, voto) on public.frases to anon;

-- Rol service_role (clave secreta de la GitHub Action): leer y marcar frases.
-- Este rol se salta RLS, pero igual necesita permisos sobre la tabla.
grant select, update on public.frases to service_role;

-- Vista de ayuda para revisar: lo pendiente, primero lo votado como incorrecto
create or replace view public.frases_pendientes
  with (security_invoker = true) as
  select id, texto, intencion_predicha, confianza, voto, creada
  from public.frases
  where not revisada
  order by voto nulls last, confianza, creada;

revoke all on public.frases_pendientes from anon;
grant select on public.frases_pendientes to service_role;
