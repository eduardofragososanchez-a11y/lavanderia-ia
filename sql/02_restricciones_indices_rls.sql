-- 02: restricciones, índices, RLS y políticas (generado por exportar_sql.py)

alter table "clientes" add constraint "clientes_pkey" PRIMARY KEY (id);
alter table "clientes" add constraint "clientes_telegram_chat_id_key" UNIQUE (telegram_chat_id);
alter table "codigos_vinculacion" add constraint "codigos_vinculacion_pkey" PRIMARY KEY (id);
alter table "equipos" add constraint "equipos_estado_check" CHECK ((estado = ANY (ARRAY['activo'::text, 'mantenimiento'::text, 'fuera_de_servicio'::text])));
alter table "equipos" add constraint "equipos_pkey" PRIMARY KEY (id);
alter table "equipos" add constraint "equipos_tipo_check" CHECK ((tipo = ANY (ARRAY['lavadora'::text, 'secadora'::text])));
alter table "equipos" add constraint "equipos_tipo_numero_key" UNIQUE (tipo, numero);
alter table "eventos_calendario" add constraint "eventos_calendario_pkey" PRIMARY KEY (grupo);
alter table "intentos_vinculacion" add constraint "intentos_vinculacion_pkey" PRIMARY KEY (chat_id);
alter table "precios_ropa" add constraint "precios_ropa_pkey" PRIMARY KEY (id);
alter table "precios_ropa" add constraint "precios_ropa_precio_check" CHECK ((precio >= (0)::numeric));
alter table "precios_ropa" add constraint "precios_ropa_prenda_servicio_key" UNIQUE (prenda, servicio);
alter table "precios_ropa" add constraint "precios_ropa_servicio_check" CHECK ((servicio = ANY (ARRAY['lavado'::text, 'secado'::text, 'lavado_secado'::text])));
alter table "reservas" add constraint "reservas_check" CHECK ((fin > inicio));
alter table "reservas" add constraint "reservas_estado_check" CHECK ((estado = ANY (ARRAY['pendiente_aprobacion'::text, 'aprobada'::text, 'rechazada'::text, 'cancelada'::text, 'completada'::text, 'no_show'::text])));
alter table "reservas" add constraint "reservas_pkey" PRIMARY KEY (id);
alter table "reservas" add constraint "sin_cruces" EXCLUDE USING gist (equipo_id WITH =, tstzrange(inicio, fin) WITH &&) WHERE ((estado = ANY (ARRAY['pendiente_aprobacion'::text, 'aprobada'::text])));
alter table "reservas" add constraint "reservas_cliente_id_fkey" FOREIGN KEY (cliente_id) REFERENCES clientes(id);
alter table "reservas" add constraint "reservas_equipo_id_fkey" FOREIGN KEY (equipo_id) REFERENCES equipos(id);

CREATE UNIQUE INDEX IF NOT EXISTS clientes_telefono_uq ON public.clientes USING btree (telefono) WHERE (telefono IS NOT NULL);

alter table "clientes" enable row level security;
alter table "codigos_vinculacion" enable row level security;
alter table "equipos" enable row level security;
alter table "eventos_calendario" enable row level security;
alter table "intentos_vinculacion" enable row level security;
alter table "precios_ropa" enable row level security;
alter table "reservas" enable row level security;
