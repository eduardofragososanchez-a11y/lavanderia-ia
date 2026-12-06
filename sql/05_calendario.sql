-- 05: sincronización con Google Calendar
-- Ejecuta cada BLOQUE por separado en el SQL Editor de Supabase.

-- ------------------------------------------------------------
-- BLOQUE 1: qué reservas ya tienen su evento en Google
-- ------------------------------------------------------------
create table if not exists eventos_calendario (
  grupo uuid primary key,
  google_event_id text not null,
  creado_en timestamptz not null default now(),
  borrado_en timestamptz
);
alter table eventos_calendario enable row level security;
revoke all on eventos_calendario from anon, authenticated;


-- ------------------------------------------------------------
-- BLOQUE 2: funciones
-- calendario_pendiente() SOLO LEE (no marca nada): se puede ejecutar a mano sin riesgo.
--   'crear'    = reserva aprobada (de hace menos de 1 día en adelante) sin evento
--   'eliminar' = evento vivo cuya reserva ya no está aprobada/completada/no_show
--                (es decir, fue cancelada o rechazada)
-- ------------------------------------------------------------
create or replace function calendario_pendiente()
returns table(accion text, grupo uuid, cliente text, inicio timestamptz, fin timestamptz,
              lavadora integer, secadora integer, google_event_id text)
language sql
as $$
  with g as (
    select r.grupo_reserva as gr, min(r.inicio) as ini, max(r.fin) as fi,
           (array_agg(r.cliente_id))[1] as cid
    from reservas r
    where r.estado = 'aprobada' and r.grupo_reserva is not null
    group by r.grupo_reserva
    having max(r.fin) > now() - interval '1 day'
  )
  select 'crear'::text, g.gr, c.nombre, g.ini, g.fi,
    (select e.numero from reservas x join equipos e on e.id = x.equipo_id
       where x.grupo_reserva = g.gr and e.tipo = 'lavadora' limit 1),
    (select e.numero from reservas x join equipos e on e.id = x.equipo_id
       where x.grupo_reserva = g.gr and e.tipo = 'secadora' limit 1),
    null::text
  from g join clientes c on c.id = g.cid
  where not exists (select 1 from eventos_calendario ev where ev.grupo = g.gr)
  union all
  select 'eliminar'::text, ev.grupo, null::text, null::timestamptz, null::timestamptz,
         null::integer, null::integer, ev.google_event_id
  from eventos_calendario ev
  where ev.borrado_en is null
    and not exists (select 1 from reservas x
                    where x.grupo_reserva = ev.grupo
                      and x.estado in ('aprobada', 'completada', 'no_show'));
$$;

create or replace function guardar_evento_calendario(p_grupo uuid, p_event_id text)
returns text
language sql
as $$
  insert into eventos_calendario (grupo, google_event_id) values (p_grupo, p_event_id)
  on conflict (grupo) do update set google_event_id = excluded.google_event_id, borrado_en = null;
  select 'ok'::text;
$$;

create or replace function marcar_evento_borrado(p_grupo uuid)
returns text
language sql
as $$
  update eventos_calendario set borrado_en = now() where grupo = p_grupo;
  select 'ok'::text;
$$;


-- ------------------------------------------------------------
-- BLOQUE 3: permisos (solo el servicio, con la secret key) y recarga
-- ------------------------------------------------------------
revoke execute on function calendario_pendiente() from public, anon, authenticated;
grant execute on function calendario_pendiente() to service_role;

revoke execute on function guardar_evento_calendario(uuid, text) from public, anon, authenticated;
grant execute on function guardar_evento_calendario(uuid, text) to service_role;

revoke execute on function marcar_evento_borrado(uuid) from public, anon, authenticated;
grant execute on function marcar_evento_borrado(uuid) to service_role;

notify pgrst, 'reload schema';
