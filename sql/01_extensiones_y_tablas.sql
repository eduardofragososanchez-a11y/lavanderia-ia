-- 01: extensiones y tablas (generado por exportar_sql.py)

create extension if not exists "btree_gist" with schema "public";
create extension if not exists "pg_stat_statements" with schema "extensions";
create extension if not exists "pgcrypto" with schema "extensions";
create extension if not exists "supabase_vault" with schema "vault";
create extension if not exists "uuid-ossp" with schema "extensions";
create extension if not exists "vector" with schema "public";

create table if not exists "clientes" (
  "id" bigint generated always as identity not null,
  "nombre" text not null,
  "telefono" text,
  "email" text,
  "telegram_chat_id" bigint,
  "activo" boolean default true,
  "creado_en" timestamp with time zone default now()
);

create table if not exists "codigos_vinculacion" (
  "id" bigint generated always as identity not null,
  "telefono" text not null,
  "codigo" text not null,
  "creado_en" timestamp with time zone default now() not null,
  "expira_en" timestamp with time zone not null,
  "usado_en" timestamp with time zone
);

create table if not exists "equipos" (
  "id" bigint generated always as identity not null,
  "tipo" text not null,
  "numero" integer not null,
  "estado" text default 'activo'::text not null
);

create table if not exists "eventos_calendario" (
  "grupo" uuid not null,
  "google_event_id" text not null,
  "creado_en" timestamp with time zone default now() not null,
  "borrado_en" timestamp with time zone
);

create table if not exists "intentos_vinculacion" (
  "chat_id" bigint not null,
  "fallos" integer default 0 not null,
  "bloqueado_hasta" timestamp with time zone
);

create table if not exists "precios_ropa" (
  "id" bigint generated always as identity not null,
  "prenda" text not null,
  "servicio" text not null,
  "precio" numeric(10,2) not null,
  "unidad" text default 'pieza'::text not null,
  "descripcion" text,
  "notas" text,
  "activo" boolean default true not null,
  "embedding" vector(1024),
  "actualizado_en" timestamp with time zone default now()
);

create table if not exists "reservas" (
  "id" bigint generated always as identity not null,
  "cliente_id" bigint not null,
  "equipo_id" bigint not null,
  "inicio" timestamp with time zone not null,
  "fin" timestamp with time zone not null,
  "estado" text default 'pendiente_aprobacion'::text not null,
  "grupo_reserva" uuid,
  "creado_en" timestamp with time zone default now(),
  "motivo_cancelacion" text,
  "cancelada_por" text,
  "cancelada_en" timestamp with time zone,
  "recordatorio_enviado_en" timestamp with time zone,
  "aviso_llegada_en" timestamp with time zone,
  "llegada_confirmada_en" timestamp with time zone
);
