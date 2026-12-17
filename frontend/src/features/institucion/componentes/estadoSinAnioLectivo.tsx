import { Link } from "react-router-dom";

import { ProblemDetailError } from "../../../api/clienteHttp";
import { Tarjeta } from "../../../shared/componentes/tarjeta";

const SUFIJO_SIN_ANIO_LECTIVO = "/sin-anio-lectivo";

/** Reconoce por su tipo de problema (no por el texto) que falta el año lectivo vigente. */
export function esErrorSinAnioLectivo(error: unknown): boolean {
  return error instanceof ProblemDetailError && error.problemType.endsWith(SUFIJO_SIN_ANIO_LECTIVO);
}

interface EstadoSinAnioLectivoProps {
  error: unknown;
}

/** Aviso con enlace a «Año y trimestres» cuando la API indica que no hay año lectivo vigente. */
export function EstadoSinAnioLectivo({ error }: EstadoSinAnioLectivoProps) {
  if (!esErrorSinAnioLectivo(error)) {
    return null;
  }
  return (
    <Tarjeta>
      <div role="status" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        <strong style={{ fontSize: 16, color: "var(--text-main)" }}>No hay un año lectivo vigente</strong>
        <p style={{ margin: 0, color: "var(--text-muted)", fontSize: 14 }}>
          Para crear secciones, asignar docentes y matricular estudiantes, primero abre el año lectivo con sus tres
          trimestres.
        </p>
        <Link
          to="/trimestres"
          style={{
            alignSelf: "flex-start",
            padding: "8px 14px",
            borderRadius: "var(--radius-pill)",
            backgroundColor: "var(--color-primary)",
            fontFamily: "var(--font-button)",
            color: "#FFFFFF",
            fontWeight: 600,
            fontSize: 13,
            textDecoration: "none",
          }}
        >
          Abrir año lectivo
        </Link>
      </div>
    </Tarjeta>
  );
}
