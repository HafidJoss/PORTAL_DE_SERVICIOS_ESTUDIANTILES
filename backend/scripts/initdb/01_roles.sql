-- Roles locales del portal (ADR-005, docs/06-estandares/base-de-datos.md).
-- portalMigrador: dueño del esquema, ejecuta Alembic.
-- portalApp: rol operativo de la API; la migración inicial le quita UPDATE/DELETE sobre "eventoAuditoria".
-- Contraseñas solo para desarrollo local.
CREATE ROLE "portalMigrador" LOGIN PASSWORD 'portalMigrador';
CREATE ROLE "portalApp" LOGIN PASSWORD 'portalApp';

ALTER DATABASE portal OWNER TO "portalMigrador";
ALTER SCHEMA public OWNER TO "portalMigrador";
GRANT CONNECT ON DATABASE portal TO "portalApp";
