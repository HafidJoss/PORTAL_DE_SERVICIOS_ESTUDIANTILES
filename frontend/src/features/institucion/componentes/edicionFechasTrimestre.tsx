import { useState, type FormEvent } from "react";

import { useActualizarFechasTrimestreApiV1InstitucionTrimestresTrimestreIdFechasPatch } from "../../../api/generated/institucion/institucion";
import type { TrimestreAdminOut } from "../../../api/generated/model";
import { ProblemDetailError } from "../../../api/clienteHttp";

interface EdicionFechasTrimestreProps {
  trimestre: TrimestreAdminOut;
  onGuardado: () => void | Promise<void>;
}

/** Acción «Editar fechas» para un trimestre Aperturado, con bloqueo optimista por versión (RF05). */
export function EdicionFechasTrimestre({ trimestre, onGuardado }: EdicionFechasTrimestreProps) {
  const [abierta, setAbierta] = useState(false);
  const [inicio, setInicio] = useState(trimestre.fecha_inicio ?? "");
  const [fin, setFin] = useState(trimestre.fecha_fin ?? "");
  const [error, setError] = useState("");
  const mutation = useActualizarFechasTrimestreApiV1InstitucionTrimestresTrimestreIdFechasPatch();

  if (trimestre.estado !== "Aperturado") {
    return null;
  }

  function abrir() {
    setInicio(trimestre.fecha_inicio ?? "");
    setFin(trimestre.fecha_fin ?? "");
    setError("");
    setAbierta(true);
  }

  async function guardar(evento: FormEvent) {
    evento.preventDefault();
    setError("");
    try {
      await mutation.mutateAsync({
        trimestreId: trimestre.id,
        data: { fecha_inicio: inicio, fecha_fin: fin, version: trimestre.version ?? 1 },
      });
      setAbierta(false);
      await onGuardado();
    } catch (err) {
      setError(err instanceof ProblemDetailError ? err.detail || err.title : "No se pudieron guardar las fechas.");
    }
  }

  const estiloBoton = {
    height: 34,
    padding: "0 14px",
    borderRadius: "var(--radius-pill)",
    border: "1px solid var(--color-primary)",
    fontFamily: "var(--font-button)",
    fontWeight: 600,
    fontSize: 13,
    cursor: "pointer",
  } as const;
  const estiloCampo = {
    padding: "6px 10px",
    borderRadius: "var(--radius-md)",
    border: "1px solid var(--border-input)",
    fontSize: 14,
  } as const;

  if (!abierta) {
    return (
      <div style={{ padding: "0 20px 14px" }}>
        <button
          type="button"
          onClick={abrir}
          style={{ ...estiloBoton, backgroundColor: "var(--bg-surface)", color: "var(--color-primary)" }}
        >
          Editar fechas
        </button>
      </div>
    );
  }

  return (
    <form
      onSubmit={guardar}
      style={{ display: "flex", flexWrap: "wrap", gap: 12, alignItems: "flex-end", padding: "0 20px 14px" }}
    >
      <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 13 }}>
        {`Inicio del ${trimestre.nombre}`}
        <input type="date" required value={inicio} onChange={(e) => setInicio(e.target.value)} style={estiloCampo} />
      </label>
      <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 13 }}>
        {`Fin del ${trimestre.nombre}`}
        <input type="date" required value={fin} onChange={(e) => setFin(e.target.value)} style={estiloCampo} />
      </label>
      <button
        type="submit"
        disabled={mutation.isPending}
        style={{ ...estiloBoton, backgroundColor: "var(--color-primary)", color: "#FFFFFF" }}
      >
        Guardar fechas
      </button>
      <button
        type="button"
        onClick={() => setAbierta(false)}
        style={{ ...estiloBoton, backgroundColor: "var(--bg-surface)", color: "var(--color-primary)" }}
      >
        Cancelar
      </button>
      {error ? (
        <p role="alert" style={{ flexBasis: "100%", margin: 0, color: "var(--status-danger-fg)", fontSize: 13 }}>
          {error}
        </p>
      ) : null}
    </form>
  );
}
