-- 03: funciones, permisos, disparadores y vistas (generado por exportar_sql.py)
set check_function_bodies = off;

CREATE OR REPLACE FUNCTION public.bloquear_equipo(p_tipo text, p_numero integer, p_desde timestamp with time zone DEFAULT now(), p_motivo text DEFAULT 'falla de equipo'::text)
 RETURNS TABLE(grupo uuid, cliente text, chat_id bigint, hora_inicio timestamp with time zone, resultado text, equipo_nuevo integer)
 LANGUAGE plpgsql
AS $function$
declare
  v_equipo bigint;
  v_r record;
  v_nuevo bigint;
  v_num int;
  v_nombre text;
  v_chat bigint;
begin
  select e.id into v_equipo
  from equipos e where e.tipo = p_tipo and e.numero = p_numero;

  if v_equipo is null then
    return query select null::uuid, null::text, null::bigint,
                        null::timestamptz, 'equipo_inexistente'::text, null::int;
    return;
  end if;

  update equipos set estado = 'mantenimiento' where id = v_equipo;

  for v_r in
    select r.id, r.grupo_reserva as g, r.cliente_id, r.inicio as ini, r.fin as fi
    from reservas r
    where r.equipo_id = v_equipo
      and r.estado in ('pendiente_aprobacion','aprobada')
      and r.inicio >= p_desde
    order by r.inicio
  loop
    -- buscar otro equipo libre del mismo tipo en el mismo horario
    select e.id, e.numero into v_nuevo, v_num
    from equipos e
    where e.tipo = p_tipo and e.estado = 'activo'
      and not exists (
        select 1 from reservas x
        where x.equipo_id = e.id
          and x.estado in ('pendiente_aprobacion','aprobada')
          and tstzrange(x.inicio, x.fin) && tstzrange(v_r.ini, v_r.fi)
      )
    order by e.numero
    limit 1;

    select c.nombre, c.telegram_chat_id into v_nombre, v_chat
    from clientes c where c.id = v_r.cliente_id;

    if v_nuevo is not null then
      update reservas set equipo_id = v_nuevo where id = v_r.id;
      return query select v_r.g, v_nombre, v_chat, v_r.ini, 'reubicada'::text, v_num;
    else
      update reservas
      set estado = 'cancelada', motivo_cancelacion = p_motivo,
          cancelada_por = 'sistema', cancelada_en = now()
      where id = v_r.id;

      -- si falla la lavadora, el secado enlazado ya no tiene sentido
      if p_tipo = 'lavadora' and v_r.g is not null then
        update reservas
        set estado = 'cancelada', motivo_cancelacion = p_motivo,
            cancelada_por = 'sistema', cancelada_en = now()
        where grupo_reserva = v_r.g
          and estado in ('pendiente_aprobacion','aprobada');
      end if;

      return query select v_r.g, v_nombre, v_chat, v_r.ini,
        (case when p_tipo = 'lavadora' then 'cancelada' else 'secado_cancelado' end)::text,
        null::int;
    end if;
  end loop;
end;
$function$;
revoke execute on function bloquear_equipo(text,integer,timestamp with time zone,text) from public, anon, authenticated;
grant execute on function bloquear_equipo(text,integer,timestamp with time zone,text) to service_role;

CREATE OR REPLACE FUNCTION public.buscar_precios(query_embedding vector, match_count integer DEFAULT 4)
 RETURNS TABLE(prenda text, servicio text, precio numeric, unidad text, descripcion text, notas text, similitud double precision)
 LANGUAGE sql
 STABLE
AS $function$
  select p.prenda, p.servicio, p.precio, p.unidad, p.descripcion, p.notas,
         1 - (p.embedding <=> query_embedding) as similitud
  from precios_ropa p
  where p.activo and p.embedding is not null
  order by p.embedding <=> query_embedding
  limit least(match_count, 10);
$function$;
revoke execute on function buscar_precios(vector,integer) from public, anon, authenticated;
grant execute on function buscar_precios(vector,integer) to service_role;

CREATE OR REPLACE FUNCTION public.calendario_pendiente()
 RETURNS TABLE(accion text, grupo uuid, cliente text, inicio timestamp with time zone, fin timestamp with time zone, lavadora integer, secadora integer, google_event_id text)
 LANGUAGE sql
AS $function$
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
$function$;
revoke execute on function calendario_pendiente() from public, anon, authenticated;
grant execute on function calendario_pendiente() to service_role;

CREATE OR REPLACE FUNCTION public.cancelar_reserva(p_reserva_id bigint, p_motivo text DEFAULT 'cancelada por el coordinador'::text, p_por text DEFAULT 'coordinador'::text)
 RETURNS TABLE(resultado text, cliente text, chat_id bigint, hora_inicio timestamp with time zone)
 LANGUAGE plpgsql
AS $function$
declare
  v_grupo uuid;
  v_cliente bigint;
  v_ini timestamptz;
  v_n int;
begin
  select r.grupo_reserva, r.cliente_id, r.inicio
    into v_grupo, v_cliente, v_ini
  from reservas r where r.id = p_reserva_id;

  if v_cliente is null then
    return query select 'no_encontrada'::text, null::text, null::bigint, null::timestamptz;
    return;
  end if;

  update reservas
  set estado = 'cancelada', motivo_cancelacion = p_motivo,
      cancelada_por = p_por, cancelada_en = now()
  where estado in ('pendiente_aprobacion','aprobada')
    and (id = p_reserva_id or (v_grupo is not null and grupo_reserva = v_grupo));
  get diagnostics v_n = row_count;

  if v_n = 0 then
    return query select 'ya_cancelada_o_cerrada'::text, null::text, null::bigint, null::timestamptz;
    return;
  end if;

  return query
  select 'ok'::text, c.nombre, c.telegram_chat_id, v_ini
  from clientes c where c.id = v_cliente;
end;
$function$;
revoke execute on function cancelar_reserva(bigint,text,text) from public, anon, authenticated;
grant execute on function cancelar_reserva(bigint,text,text) to service_role;

CREATE OR REPLACE FUNCTION public.cliente_vinculado(p_chat_id bigint)
 RETURNS TABLE(vinculado boolean, nombre text)
 LANGUAGE sql
 STABLE
AS $function$
  select true, c.nombre
  from clientes c
  where c.telegram_chat_id = p_chat_id and c.activo is not false
  union all
  select false, null::text
  where not exists (
    select 1 from clientes c
    where c.telegram_chat_id = p_chat_id and c.activo is not false
  )
  limit 1;
$function$;
revoke execute on function cliente_vinculado(bigint) from public, anon, authenticated;
grant execute on function cliente_vinculado(bigint) to service_role;

CREATE OR REPLACE FUNCTION public.crear_reserva(p_nombre text, p_telefono text, p_servicio text, p_inicio timestamp with time zone)
 RETURNS TABLE(motivo text, grupo uuid, lavadora_numero integer, secadora_numero integer)
 LANGUAGE plpgsql
AS $function$
declare
  v_cliente bigint;
  v_lav bigint;
  v_sec bigint;
  v_res text;
  v_grupo uuid := gen_random_uuid();
  v_lav_num int;
  v_sec_num int;
begin
  if p_servicio not in ('lavado','lavado_secado') then
    return query select 'servicio_invalido'::text, null::uuid, null::int, null::int;
    return;
  end if;

  if coalesce(trim(p_nombre), '') = '' or coalesce(trim(p_telefono), '') = '' then
    return query select 'datos_incompletos'::text, null::uuid, null::int, null::int;
    return;
  end if;

  select d.equipo_asignado, d.motivo into v_lav, v_res
  from disponibilidad('lavadora', p_inicio) d;

  if v_res <> 'ok' then
    return query select v_res, null::uuid, null::int, null::int;
    return;
  end if;

  if p_servicio = 'lavado_secado' then
    select d.equipo_asignado, d.motivo into v_sec, v_res
    from disponibilidad('secadora', p_inicio + interval '35 minutes') d;

    if v_res <> 'ok' then
      return query select ('secadora_' || v_res)::text, null::uuid, null::int, null::int;
      return;
    end if;
  end if;

  insert into clientes (nombre, telefono)
  values (trim(p_nombre), trim(p_telefono))
  on conflict (telefono) where telefono is not null
  do update set nombre = clientes.nombre
  returning id into v_cliente;

  begin
    insert into reservas (cliente_id, equipo_id, inicio, fin, grupo_reserva)
    values (v_cliente, v_lav, p_inicio, p_inicio + interval '35 minutes', v_grupo);

    if p_servicio = 'lavado_secado' then
      insert into reservas (cliente_id, equipo_id, inicio, fin, grupo_reserva)
      values (v_cliente, v_sec,
              p_inicio + interval '35 minutes',
              p_inicio + interval '70 minutes', v_grupo);
    end if;
  exception when exclusion_violation then
    return query select 'sin_disponibilidad'::text, null::uuid, null::int, null::int;
    return;
  end;

  select e.numero into v_lav_num from equipos e where e.id = v_lav;
  if v_sec is not null then
    select e.numero into v_sec_num from equipos e where e.id = v_sec;
  end if;

  return query select 'ok'::text, v_grupo, v_lav_num, v_sec_num;
end;
$function$;
revoke execute on function crear_reserva(text,text,text,timestamp with time zone) from public, anon, authenticated;
grant execute on function crear_reserva(text,text,text,timestamp with time zone) to service_role;

CREATE OR REPLACE FUNCTION public.crear_reserva_telegram(p_chat_id bigint, p_servicio text, p_inicio timestamp with time zone)
 RETURNS TABLE(motivo text, grupo uuid, lavadora_numero integer, secadora_numero integer, cliente text, telefono text)
 LANGUAGE plpgsql
AS $function$
declare
  v_tope constant int := 4;
  v_nombre text;
  v_tel text;
  v_activas int;
  r record;
begin
  select c.nombre, c.telefono into v_nombre, v_tel
  from clientes c
  where c.telegram_chat_id = p_chat_id and c.activo is not false
  limit 1;

  if v_tel is null then
    return query select 'no_vinculado'::text, null::uuid, null::int,
                        null::int, null::text, null::text;
    return;
  end if;

  select count(distinct x.grupo_reserva) into v_activas
  from reservas x
  join clientes c on c.id = x.cliente_id
  where c.telegram_chat_id = p_chat_id
    and x.estado in ('pendiente_aprobacion', 'aprobada')
    and x.inicio >= now();

  if v_activas >= v_tope then
    return query select 'limite_alcanzado'::text, null::uuid, null::int,
                        null::int, v_nombre, v_tel;
    return;
  end if;

  select * into r from crear_reserva(v_nombre, v_tel, p_servicio, p_inicio);

  return query select r.motivo, r.grupo, r.lavadora_numero,
                      r.secadora_numero, v_nombre, v_tel;
end;
$function$;
revoke execute on function crear_reserva_telegram(bigint,text,timestamp with time zone) from public, anon, authenticated;
grant execute on function crear_reserva_telegram(bigint,text,timestamp with time zone) to service_role;

CREATE OR REPLACE FUNCTION public.dias_reserva()
 RETURNS TABLE(dia1 text, corta1 text, dia2 text, corta2 text)
 LANGUAGE sql
 STABLE
AS $function$
  with h as (select (now() at time zone 'America/Mexico_City')::date as hoy)
  select to_char(hoy + 1, 'YYYYMMDD'), to_char(hoy + 1, 'DD/MM'),
         to_char(hoy + 2, 'YYYYMMDD'), to_char(hoy + 2, 'DD/MM')
  from h;
$function$;
revoke execute on function dias_reserva() from public, anon, authenticated;
grant execute on function dias_reserva() to service_role;

CREATE OR REPLACE FUNCTION public.disponibilidad(p_tipo text, p_inicio timestamp with time zone)
 RETURNS TABLE(equipo_asignado bigint, motivo text)
 LANGUAGE plpgsql
 STABLE
AS $function$
declare
  v_dias_min int := 1;  -- 1 = mañana es la reserva de última hora
  v_dias_max int := 2;  -- 2 = hasta pasado mañana
  v_local timestamp := p_inicio at time zone 'America/Mexico_City';
  v_hoy date := (now() at time zone 'America/Mexico_City')::date;
  v_min int;
  v_fin timestamptz := p_inicio + interval '35 minutes';
  v_equipo bigint;
begin
  if p_tipo not in ('lavadora','secadora') then
    return query select null::bigint, 'tipo_invalido'::text;
    return;
  end if;

  if v_local::date < v_hoy then
    return query select null::bigint, 'horario_pasado'::text;
    return;
  end if;

  if v_local::date < v_hoy + v_dias_min then
    return query select null::bigint, 'muy_tarde'::text;
    return;
  end if;

  if v_local::date > v_hoy + v_dias_max then
    return query select null::bigint, 'excede_anticipacion'::text;
    return;
  end if;

  if p_inicio < now() then
    return query select null::bigint, 'horario_pasado'::text;
    return;
  end if;

  -- minutos transcurridos desde las 9:00
  v_min := (extract(hour from v_local) * 60 + extract(minute from v_local) - 540)::int;

  if extract(second from v_local) <> 0
     or v_min < 0 or v_min > 630 or v_min % 35 <> 0 then
    return query select null::bigint, 'horario_no_valido'::text;
    return;
  end if;

  select e.id into v_equipo
  from equipos e
  where e.tipo = p_tipo
    and e.estado = 'activo'
    and not exists (
      select 1 from reservas r
      where r.equipo_id = e.id
        and r.estado in ('pendiente_aprobacion','aprobada')
        and tstzrange(r.inicio, r.fin) && tstzrange(p_inicio, v_fin)
    )
  order by e.numero
  limit 1;

  if v_equipo is null then
    return query select null::bigint, 'sin_disponibilidad'::text;
  else
    return query select v_equipo, 'ok'::text;
  end if;
end;
$function$;
revoke execute on function disponibilidad(text,timestamp with time zone) from public, anon, authenticated;
grant execute on function disponibilidad(text,timestamp with time zone) to anon;
grant execute on function disponibilidad(text,timestamp with time zone) to authenticated;
grant execute on function disponibilidad(text,timestamp with time zone) to service_role;

CREATE OR REPLACE FUNCTION public.generar_codigo_vinculacion(p_telefono text)
 RETURNS TABLE(resultado text, codigo text, expira_en timestamp with time zone)
 LANGUAGE plpgsql
AS $function$
declare
  v_tel text;
  v_cod text;
begin
  v_tel := regexp_replace(coalesce(p_telefono, ''), '\D', '', 'g');
  if length(v_tel) < 10 then
    return query select 'telefono_invalido'::text, null::text, null::timestamptz;
    return;
  end if;

  delete from codigos_vinculacion c
  where c.telefono = v_tel and c.usado_en is null;

  loop
    v_cod := lpad(floor(random() * 1000000)::int::text, 6, '0');
    exit when not exists (
      select 1 from codigos_vinculacion c
      where c.codigo = v_cod and c.usado_en is null and c.expira_en > now());
  end loop;

  insert into codigos_vinculacion (telefono, codigo, expira_en)
  values (v_tel, v_cod, now() + interval '15 minutes');

  return query select 'ok'::text, v_cod, now() + interval '15 minutes';
end;
$function$;
revoke execute on function generar_codigo_vinculacion(text) from public, anon, authenticated;
grant execute on function generar_codigo_vinculacion(text) to service_role;

CREATE OR REPLACE FUNCTION public.guardar_evento_calendario(p_grupo uuid, p_event_id text)
 RETURNS text
 LANGUAGE sql
AS $function$
  insert into eventos_calendario (grupo, google_event_id) values (p_grupo, p_event_id)
  on conflict (grupo) do update set google_event_id = excluded.google_event_id, borrado_en = null;
  select 'ok'::text;
$function$;
revoke execute on function guardar_evento_calendario(uuid,text) from public, anon, authenticated;
grant execute on function guardar_evento_calendario(uuid,text) to service_role;

CREATE OR REPLACE FUNCTION public.horarios_disponibles(p_servicio text, p_fecha date)
 RETURNS TABLE(hora text, inicio timestamp with time zone)
 LANGUAGE plpgsql
 STABLE
AS $function$
declare
  k int;
  v_inicio timestamptz;
  v_lav text;
  v_sec text;
begin
  if p_servicio not in ('lavado','lavado_secado') then
    return;
  end if;

  for k in 0..18 loop
    v_inicio := ((p_fecha + time '09:00') + (k * interval '35 minutes'))
                at time zone 'America/Mexico_City';

    select d.motivo into v_lav from disponibilidad('lavadora', v_inicio) d;
    if v_lav <> 'ok' then
      continue;
    end if;

    if p_servicio = 'lavado_secado' then
      select d.motivo into v_sec
      from disponibilidad('secadora', v_inicio + interval '35 minutes') d;
      if v_sec <> 'ok' then
        continue;
      end if;
    end if;

    hora := to_char(v_inicio at time zone 'America/Mexico_City', 'HH24:MI');
    inicio := v_inicio;
    return next;
  end loop;
end;
$function$;
revoke execute on function horarios_disponibles(text,date) from public, anon, authenticated;
grant execute on function horarios_disponibles(text,date) to service_role;

CREATE OR REPLACE FUNCTION public.liberar_equipo(p_tipo text, p_numero integer)
 RETURNS TABLE(resultado text)
 LANGUAGE plpgsql
AS $function$
begin
  update equipos set estado = 'activo'
  where tipo = p_tipo and numero = p_numero;

  if not found then
    return query select 'equipo_inexistente'::text;
    return;
  end if;

  return query select 'ok'::text;
end;
$function$;
revoke execute on function liberar_equipo(text,integer) from public, anon, authenticated;
grant execute on function liberar_equipo(text,integer) to service_role;

CREATE OR REPLACE FUNCTION public.listar_reservas(p_estado text DEFAULT NULL::text, p_fecha date DEFAULT NULL::date)
 RETURNS TABLE(reserva_id bigint, grupo uuid, cliente text, telefono text, hora_inicio timestamp with time zone, estado text, lavadora integer, secadora integer)
 LANGUAGE sql
 STABLE
AS $function$
  select min(r.id), r.grupo_reserva, c.nombre, c.telefono, min(r.inicio), min(r.estado),
         max(e.numero) filter (where e.tipo = 'lavadora'),
         max(e.numero) filter (where e.tipo = 'secadora')
  from reservas r
  join equipos e on e.id = r.equipo_id
  join clientes c on c.id = r.cliente_id
  where (case when p_estado is null
              then r.estado in ('pendiente_aprobacion','aprobada')
              else r.estado = p_estado end)
    and (p_fecha is null
         or (r.inicio at time zone 'America/Mexico_City')::date = p_fecha)
  group by r.grupo_reserva, c.nombre, c.telefono
  order by min(r.inicio);
$function$;
revoke execute on function listar_reservas(text,date) from public, anon, authenticated;
grant execute on function listar_reservas(text,date) to service_role;

CREATE OR REPLACE FUNCTION public.llegadas_pendientes()
 RETURNS TABLE(grupo uuid, cliente text, hora_inicio timestamp with time zone, lavadora integer, secadora integer)
 LANGUAGE sql
AS $function$
  with g as (
    select r.grupo_reserva as gr, min(r.inicio) as ini,
           (array_agg(r.cliente_id))[1] as cid
    from reservas r
    where r.estado = 'aprobada' and r.aviso_llegada_en is null
    group by r.grupo_reserva
    having min(r.inicio) <= now() - interval '15 minutes'
       and min(r.inicio) > now() - interval '2 hours'
  ),
  marcadas as (
    update reservas r set aviso_llegada_en = now()
    from g where r.grupo_reserva = g.gr
    returning r.id
  )
  select g.gr, c.nombre, g.ini,
    (select e.numero from reservas x join equipos e on e.id = x.equipo_id
       where x.grupo_reserva = g.gr and e.tipo = 'lavadora' limit 1),
    (select e.numero from reservas x join equipos e on e.id = x.equipo_id
       where x.grupo_reserva = g.gr and e.tipo = 'secadora' limit 1)
  from g join clientes c on c.id = g.cid;
$function$;
revoke execute on function llegadas_pendientes() from public, anon, authenticated;
grant execute on function llegadas_pendientes() to service_role;

CREATE OR REPLACE FUNCTION public.marcar_evento_borrado(p_grupo uuid)
 RETURNS text
 LANGUAGE sql
AS $function$
  update eventos_calendario set borrado_en = now() where grupo = p_grupo;
  select 'ok'::text;
$function$;
revoke execute on function marcar_evento_borrado(uuid) from public, anon, authenticated;
grant execute on function marcar_evento_borrado(uuid) to service_role;

CREATE OR REPLACE FUNCTION public.recordatorios_pendientes()
 RETURNS TABLE(grupo uuid, chat_id bigint, cliente text, hora_inicio timestamp with time zone, lavadora integer, secadora integer)
 LANGUAGE sql
AS $function$
  with g as (
    select r.grupo_reserva as gr, min(r.inicio) as ini,
           (array_agg(r.cliente_id))[1] as cid
    from reservas r
    where r.estado = 'aprobada' and r.recordatorio_enviado_en is null
    group by r.grupo_reserva
    having min(r.inicio) > now() and min(r.inicio) <= now() + interval '60 minutes'
  ),
  marcadas as (
    update reservas r set recordatorio_enviado_en = now()
    from g where r.grupo_reserva = g.gr
    returning r.id
  )
  select g.gr, c.telegram_chat_id, c.nombre, g.ini,
    (select e.numero from reservas x join equipos e on e.id = x.equipo_id
       where x.grupo_reserva = g.gr and e.tipo = 'lavadora' limit 1),
    (select e.numero from reservas x join equipos e on e.id = x.equipo_id
       where x.grupo_reserva = g.gr and e.tipo = 'secadora' limit 1)
  from g join clientes c on c.id = g.cid
  where c.telegram_chat_id is not null;
$function$;
revoke execute on function recordatorios_pendientes() from public, anon, authenticated;
grant execute on function recordatorios_pendientes() to service_role;

CREATE OR REPLACE FUNCTION public.reservas_cliente(p_chat_id bigint)
 RETURNS TABLE(grupo uuid, hora_inicio timestamp with time zone, estado text, servicio text)
 LANGUAGE sql
 STABLE
AS $function$
  select r.grupo_reserva, min(r.inicio), min(r.estado),
         case when count(*) > 1 then 'lavado_secado' else 'lavado' end
  from reservas r
  join clientes c on c.id = r.cliente_id
  where c.telegram_chat_id = p_chat_id
    and r.estado in ('pendiente_aprobacion', 'aprobada')
    and r.inicio >= now()
  group by r.grupo_reserva
  order by min(r.inicio);
$function$;
revoke execute on function reservas_cliente(bigint) from public, anon, authenticated;
grant execute on function reservas_cliente(bigint) to service_role;

CREATE OR REPLACE FUNCTION public.resolver_reserva(p_grupo uuid, p_accion text)
 RETURNS TABLE(resultado text, cliente text, chat_id bigint, hora_inicio timestamp with time zone, lavadora integer, secadora integer)
 LANGUAGE plpgsql
AS $function$
declare
  v_nuevo text;
  v_n int;
  v_id bigint;
begin
  if p_accion not in ('aprobar','rechazar','llego','noshow') then
    return query select 'accion_invalida'::text, null::text, null::bigint,
                        null::timestamptz, null::int, null::int;
    return;
  end if;

  if p_accion = 'llego' then
    update reservas r set llegada_confirmada_en = now()
    where r.grupo_reserva = p_grupo and r.estado = 'aprobada'
      and r.llegada_confirmada_en is null;
    get diagnostics v_n = row_count;
    return query select (case when v_n = 0 then 'ya_resuelta' else 'llegada_confirmada' end)::text,
                        null::text, null::bigint, null::timestamptz, null::int, null::int;
    return;
  end if;

  if p_accion = 'noshow' then
    select r.id into v_id from reservas r
    where r.grupo_reserva = p_grupo and r.estado = 'aprobada'
      and r.llegada_confirmada_en is null
    order by r.inicio limit 1;
    if v_id is null then
      return query select 'ya_resuelta'::text, null::text, null::bigint,
                          null::timestamptz, null::int, null::int;
      return;
    end if;
    perform cancelar_reserva(v_id, 'No se presentó');
  else
    v_nuevo := case p_accion when 'aprobar' then 'aprobada' else 'rechazada' end;

    update reservas r
    set estado = v_nuevo,
        motivo_cancelacion = case when p_accion = 'rechazar' then 'rechazada por el coordinador' end,
        cancelada_por = case when p_accion = 'rechazar' then 'coordinador' end,
        cancelada_en = case when p_accion = 'rechazar' then now() end
    where r.grupo_reserva = p_grupo and r.estado = 'pendiente_aprobacion';
    get diagnostics v_n = row_count;

    if v_n = 0 then
      return query select 'ya_resuelta'::text, null::text, null::bigint,
                          null::timestamptz, null::int, null::int;
      return;
    end if;
  end if;

  return query
  select 'ok'::text, c.nombre, c.telegram_chat_id, min(r.inicio),
         max(e.numero) filter (where e.tipo = 'lavadora'),
         max(e.numero) filter (where e.tipo = 'secadora')
  from reservas r
  join equipos e on e.id = r.equipo_id
  join clientes c on c.id = r.cliente_id
  where r.grupo_reserva = p_grupo
  group by c.nombre, c.telegram_chat_id;
end;
$function$;
revoke execute on function resolver_reserva(uuid,text) from public, anon, authenticated;
grant execute on function resolver_reserva(uuid,text) to service_role;

CREATE OR REPLACE FUNCTION public.resumen_diario()
 RETURNS TABLE(texto text)
 LANGUAGE sql
AS $function$
  with hoy as (
    select r.grupo_reserva, min(r.inicio) as ini,
           (array_agg(r.cliente_id))[1] as cid
    from reservas r
    where r.estado = 'aprobada'
      and (r.inicio at time zone 'America/Mexico_City')::date
          = (now() at time zone 'America/Mexico_City')::date
    group by r.grupo_reserva
  ),
  lista as (
    select count(*) as n,
           string_agg('• ' || to_char(h.ini at time zone 'America/Mexico_City', 'HH24:MI')
                      || ' ' || c.nombre, E'\n' order by h.ini) as t
    from hoy h join clientes c on c.id = h.cid
  ),
  pend as (
    select count(distinct grupo_reserva) as n
    from reservas where estado = 'pendiente_aprobacion'
  ),
  mant as (
    select string_agg(tipo || ' ' || numero, ', ') as t
    from equipos where estado = 'mantenimiento'
  )
  select '☀️ Resumen del día' || E'\n\n'
      || 'Reservas de hoy: ' || (select n from lista)
      || coalesce(E'\n' || (select t from lista), '') || E'\n\n'
      || 'Pendientes de aprobar: ' || (select n from pend) || E'\n'
      || 'Equipos en mantenimiento: ' || coalesce((select t from mant), 'ninguno');
$function$;
revoke execute on function resumen_diario() from public, anon, authenticated;
grant execute on function resumen_diario() to service_role;

CREATE OR REPLACE FUNCTION public.vincular_con_codigo(p_codigo text, p_chat_id bigint, p_nombre text DEFAULT 'Cliente'::text)
 RETURNS text
 LANGUAGE plpgsql
AS $function$
declare
  v_c record;
begin
  if exists (select 1 from intentos_vinculacion i
             where i.chat_id = p_chat_id and i.bloqueado_hasta > now()) then
    return 'bloqueado';
  end if;

  select c.id, c.telefono into v_c
  from codigos_vinculacion c
  where c.codigo = trim(coalesce(p_codigo, ''))
    and c.usado_en is null and c.expira_en > now()
  order by c.creado_en desc limit 1;

  if not found then
    insert into intentos_vinculacion as i (chat_id, fallos)
    values (p_chat_id, 1)
    on conflict (chat_id) do update
      set fallos = i.fallos + 1,
          bloqueado_hasta = case when i.fallos + 1 >= 5
                                 then now() + interval '15 minutes'
                                 else i.bloqueado_hasta end;
    return 'codigo_invalido';
  end if;

  update clientes set telegram_chat_id = null
  where telegram_chat_id = p_chat_id and telefono is distinct from v_c.telefono;

  insert into clientes (nombre, telefono, telegram_chat_id)
  values (coalesce(nullif(trim(p_nombre), ''), 'Cliente'), v_c.telefono, p_chat_id)
  on conflict (telefono) where telefono is not null
  do update set telegram_chat_id = excluded.telegram_chat_id;

  update codigos_vinculacion set usado_en = now() where id = v_c.id;
  delete from intentos_vinculacion where chat_id = p_chat_id;
  return 'ok';
end;
$function$;
revoke execute on function vincular_con_codigo(text,bigint,text) from public, anon, authenticated;
grant execute on function vincular_con_codigo(text,bigint,text) to service_role;

CREATE OR REPLACE FUNCTION public.vincular_telegram(p_telefono text, p_chat_id bigint, p_nombre text DEFAULT 'Cliente'::text)
 RETURNS text
 LANGUAGE plpgsql
AS $function$
begin
  if coalesce(trim(p_telefono), '') = '' then
    return 'telefono_invalido';
  end if;

  update clientes set telegram_chat_id = null
  where telegram_chat_id = p_chat_id
    and telefono is distinct from trim(p_telefono);

  insert into clientes (nombre, telefono, telegram_chat_id)
  values (coalesce(nullif(trim(p_nombre), ''), 'Cliente'), trim(p_telefono), p_chat_id)
  on conflict (telefono) where telefono is not null
  do update set telegram_chat_id = excluded.telegram_chat_id;

  return 'ok';
end;
$function$;
revoke execute on function vincular_telegram(text,bigint,text) from public, anon, authenticated;


notify pgrst, 'reload schema';
