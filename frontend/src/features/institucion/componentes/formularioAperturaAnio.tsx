import { useState, type FormEvent } from "react";

import { useAbrirAnioLectivoApiV1InstitucionAniosLectivosPost } from "../../../api/generated/institucion/institucion";
import { ProblemDetailError } from "../../../api/clienteHttp";
import { Tarjeta } from "../../../shared/componentes/tarjeta";

const NOMBRES_TRIMESTRE = ["I Trimestre", "II Trimestre", "III Trimestre"] as const;

/** Fechas sugeridas (mes-día) del calendario escolar; el Administrador siempre puede editarlas. */
const FECHAS_SUGERIDAS: ReadonlyArray<readonly [string, string]> = [
  ["03-02", "05-29"],
  ["06-08", "09-11"],
  ["09-21", "12-18"],
];

interface FechasTrimestre {
  inicio: string;
  fin: string;
}

function fechasSugeridas(anio: number): FechasTrimestre[] {
  return FECHAS_SUGERIDAS.map(([inicio, fin]) => ({ inicio: `${anio}-${inicio}`, fin: `${anio}-${fin}` }));
}

/** Índice del trimestre que nombra el detalle de la API («II Trimestre: …»), o -1 si no nombra ninguno. */
function trimestreSenalado(detalle: string): number {
  return NOMBRES_TRIMESTRE.findIndex((nombre) => detalle.startsWith(`${nombre}:`));
}

interface FormularioAperturaAnioProps {
  onAbierto: () => void | Promise<void>;
}

export function FormularioAperturaAnio({ onAbierto }: FormularioAperturaAnioProps) {
  const anioSugerido = new Date().getFullYear();
  const [anio, setAnio] = useState(String(anioSugerido));
  const [fechas, setFechas] = useState<FechasTrimestre[]>(() => fechasSugeridas(anioSugerido));
  const [error, setError] = useState("");
  const abrirMutation = useAbrirAnioLectivoApiV1InstitucionAniosLectivosPost();

  function cambiarAnio(valor: string) {
    setAnio(valor);
    const numero = Number(valor);
    // Mientras el Administrador no edite fechas, las sugeridas siguen al año escrito.
    if (/^\d{4}$/.test(valor) && fechas.every((f, i) => f.inicio.slice(5) === FECHAS_SUGERIDAS[i][0])) {
      setFechas((actuales) =>
        actuales.map((f) => ({ inicio: `${numero}${f.inicio.slice(4)}`, fin: `${numero}${f.fin.slice(4)}` })),
      );
    }
  }

  function cambiarFecha(indice: number, campo: keyof FechasTrimestre, valor: string) {
    setFechas((actuales) => actuales.map((f, i) => (i === indice ? { ...f, [campo]: valor } : f)));
  }

  async function confirmar(evento: FormEvent) {
    evento.preventDefault();
    setError("");
    try {
      await abrirMutation.mutateAsync({
        data: {
          anio: Number(anio),
          trimestres: fechas.map((f, i) => ({ numero: i + 1, fecha_inicio: f.inicio, fecha_fin: f.fin })),
        },
      });
      await onAbierto();
    } catch (err) {
      setError(err instanceof ProblemDetailError ? err.detail || err.title : "No se pudo abrir el año lectivo.");
    }
  }

  const indiceConError = error ? trimestreSenalado(error) : -1;
  const estiloCampo = {
    padding: "8px 10px",
    borderRadius: "var(--radius-md)",
    border: "1px solid var(--border-input)",
    fontSize: 14,
  } as const;
  const alerta = (texto: string) => (
    <p role="alert" style={{ margin: 0, color: "var(--status-danger-fg)", fontSize: 13 }}>
      {texto}
    </p>
  );

  return (
    <Tarjeta>
      <form onSubmit={confirmar} style={{ display: "flex", flexDirection: "column", gap: 16 }}>
        <div>
          <h2 style={{ margin: 0, fontFamily: "var(--font-heading)", fontSize: 20, color: "var(--text-main)" }}>
            Abrir año lectivo
          </h2>
          <p style={{ margin: "6px 0 0", color: "var(--text-muted)", fontSize: 14 }}>
            Aún no hay un año lectivo vigente. Indica el año y las fechas de sus tres trimestres; quedarán en
            estado Aperturado.
          </p>
        </div>

        <label style={{ display: "flex", flexDirection: "column", gap: 4, maxWidth: 160, fontSize: 13 }}>
          Año lectivo
          <input
            type="number"
            min={2020}
            max={2100}
            required
            value={anio}
            onChange={(e) => cambiarAnio(e.target.value)}
            style={estiloCampo}
          />
        </label>

        {NOMBRES_TRIMESTRE.map((nombre, i) => (
          <fieldset
            key={nombre}
            aria-label={nombre}
            style={{
              display: "flex",
              flexWrap: "wrap",
              gap: 12,
              margin: 0,
              padding: 12,
              borderRadius: "var(--radius-md)",
              border: `1px solid ${indiceConError === i ? "var(--status-danger-fg)" : "var(--border-subtle)"}`,
            }}
          >
            <legend style={{ fontWeight: 600, fontSize: 14, padding: "0 4px" }}>{nombre}</legend>
            <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 13 }}>
              {`Inicio del ${nombre}`}
              <input
                type="date"
                required
                value={fechas[i].inicio}
                onChange={(e) => cambiarFecha(i, "inicio", e.target.value)}
                style={estiloCampo}
              />
            </label>
            <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 13 }}>
              {`Fin del ${nombre}`}
              <input
                type="date"
                required
                value={fechas[i].fin}
                onChange={(e) => cambiarFecha(i, "fin", e.target.value)}
                style={estiloCampo}
              />
            </label>
            {indiceConError === i ? <div style={{ flexBasis: "100%" }}>{alerta(error)}</div> : null}
          </fieldset>
        ))}

        {error && indiceConError === -1 ? alerta(error) : null}

        <button
          type="submit"
          disabled={abrirMutation.isPending}
          style={{
            alignSelf: "flex-start",
            padding: "10px 18px",
            borderRadius: "var(--radius-pill)",
            border: "none",
            backgroundColor: "var(--color-primary)",
            color: "#FFFFFF",
            fontFamily: "var(--font-button)",
            fontWeight: 600,
            cursor: abrirMutation.isPending ? "wait" : "pointer",
          }}
        >
          Abrir año lectivo
        </button>
      </form>
    </Tarjeta>
  );
}
