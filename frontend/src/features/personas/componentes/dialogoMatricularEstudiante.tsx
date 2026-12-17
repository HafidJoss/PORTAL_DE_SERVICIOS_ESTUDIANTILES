import { useState } from "react";
import { X } from "lucide-react";

import { ProblemDetailError } from "../../../api/clienteHttp";
import { useRegistrarMatriculaAnioApiV1MatriculasMatriculasPost } from "../../../api/generated/matriculas/matriculas";
import type { CuentaPersonaOut, EstudianteSinSeccionOut } from "../../../api/generated/model";

interface DialogoMatricularEstudianteProps {
  cuenta: CuentaPersonaOut;
  anio: number;
  codigoInicial?: string | null;
  onCerrar: () => void;
  onMatriculado: (resultado: EstudianteSinSeccionOut) => Promise<void> | void;
}

const GRADOS_POR_NIVEL: Record<"Primaria" | "Secundaria", readonly number[]> = {
  Primaria: [1, 2, 3, 4, 5, 6],
  Secundaria: [1, 2, 3, 4, 5],
};

export function DialogoMatricularEstudiante({
  cuenta,
  anio,
  codigoInicial,
  onCerrar,
  onMatriculado,
}: DialogoMatricularEstudianteProps) {
  const codigoBase = codigoInicial ?? cuenta.codigo_siagie ?? "";
  const tieneFicha = Boolean(codigoBase);

  const [codigoSiagie, setCodigoSiagie] = useState(codigoBase);
  const [confirmacionCodigo, setConfirmacionCodigo] = useState(codigoBase);
  const [nivel, setNivel] = useState<"Primaria" | "Secundaria">("Secundaria");
  const [grado, setGrado] = useState<number>(1);
  const [errorCodigo, setErrorCodigo] = useState("");
  const [errorGeneral, setErrorGeneral] = useState("");

  const registrarMutation = useRegistrarMatriculaAnioApiV1MatriculasMatriculasPost();

  function cambiarNivel(nuevoNivel: "Primaria" | "Secundaria") {
    setNivel(nuevoNivel);
    const maxGrado = nuevoNivel === "Primaria" ? 6 : 5;
    if (grado > maxGrado) {
      setGrado(maxGrado);
    }
  }

  async function manejarEnviar() {
    setErrorCodigo("");
    setErrorGeneral("");

    const limpio = codigoSiagie.trim();
    const confirmacionLimpia = confirmacionCodigo.trim();

    if (!/^\d{14}$/.test(limpio)) {
      setErrorCodigo("El código SIAGIE debe tener exactamente 14 dígitos numéricos.");
      return;
    }
    if (!tieneFicha && limpio !== confirmacionLimpia) {
      setErrorCodigo("La confirmación del código SIAGIE no coincide.");
      return;
    }

    try {
      const resp = await registrarMutation.mutateAsync({
        data: {
          persona_id: cuenta.id,
          codigo_siagie: limpio,
          nivel,
          grado,
        },
      });
      if (resp.status === 201) {
        await onMatriculado(resp.data);
      }
    } catch (err) {
      if (err instanceof ProblemDetailError) {
        const detalle = err.detail || err.title;
        if (err.status === 409 && /c[oó]digo|siagie|ficha/i.test(detalle)) {
          setErrorCodigo(detalle);
        } else if (err.status === 422 && /c[oó]digo|siagie|14/i.test(detalle)) {
          setErrorCodigo(detalle);
        } else {
          setErrorGeneral(detalle);
        }
      } else {
        setErrorGeneral("No se pudo registrar la matrícula del estudiante.");
      }
    }
  }

  return (
    <section
      role="dialog"
      aria-label={`Matricular a ${cuenta.nombre}`}
      style={{
        backgroundColor: "var(--bg-surface)",
        border: "1px solid var(--color-primary)",
        borderRadius: "var(--radius-xl)",
        padding: 20,
        display: "flex",
        flexDirection: "column",
        gap: 14,
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
        <div>
          <h3 style={{ margin: 0, fontFamily: "var(--font-heading)", fontSize: 16 }}>
            Matricular en el año {anio}
          </h3>
          <div style={{ fontSize: 13, color: "var(--text-muted)", marginTop: 2 }}>
            {cuenta.nombre} · DNI {cuenta.dni}
          </div>
        </div>
        <button
          type="button"
          aria-label="Cerrar diálogo de matrícula"
          onClick={onCerrar}
          style={{
            width: 34,
            height: 34,
            border: "none",
            borderRadius: "50%",
            background: "transparent",
            color: "var(--text-secondary)",
            cursor: "pointer",
            display: "inline-flex",
            alignItems: "center",
            justifyContent: "center",
          }}
        >
          <X size={18} />
        </button>
      </div>

      {errorGeneral ? (
        <div
          role="alert"
          style={{
            padding: "10px 14px",
            borderRadius: 12,
            backgroundColor: "#FEF2F2",
            color: "#991B1B",
            fontSize: 13,
          }}
        >
          {errorGeneral}
        </div>
      ) : null}

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))",
          gap: 12,
        }}
      >
        <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 12 }}>
          <span>Código SIAGIE (14 dígitos)</span>
          <input
            type="text"
            inputMode="numeric"
            maxLength={14}
            readOnly={tieneFicha}
            aria-invalid={Boolean(errorCodigo)}
            value={codigoSiagie}
            onChange={(e) => {
              setCodigoSiagie(e.target.value);
              if (errorCodigo) setErrorCodigo("");
            }}
            placeholder="05123487210301"
            style={{
              height: 40,
              padding: "0 12px",
              borderRadius: 10,
              border: `1px solid ${errorCodigo ? "#DC2626" : "var(--border-input)"}`,
              backgroundColor: tieneFicha ? "var(--bg-subtle)" : "var(--bg-surface)",
              color: "var(--text-main)",
            }}
          />
          {errorCodigo ? (
            <span role="alert" style={{ fontSize: 12, color: "#991B1B" }}>
              {errorCodigo}
            </span>
          ) : null}
        </label>

        {!tieneFicha ? (
          <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 12 }}>
            <span>Confirmar código SIAGIE</span>
            <input
              type="text"
              inputMode="numeric"
              maxLength={14}
              value={confirmacionCodigo}
              onChange={(e) => {
                setConfirmacionCodigo(e.target.value);
                if (errorCodigo) setErrorCodigo("");
              }}
              placeholder="Repite los 14 dígitos"
              style={{
                height: 40,
                padding: "0 12px",
                borderRadius: 10,
                border: "1px solid var(--border-input)",
                backgroundColor: "var(--bg-surface)",
                color: "var(--text-main)",
              }}
            />
          </label>
        ) : null}

        <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 12 }}>
          <span>Nivel</span>
          <select
            value={nivel}
            onChange={(e) => cambiarNivel(e.target.value as "Primaria" | "Secundaria")}
            style={{
              height: 40,
              padding: "0 12px",
              borderRadius: 10,
              border: "1px solid var(--border-input)",
              backgroundColor: "var(--bg-surface)",
              color: "var(--text-main)",
            }}
          >
            <option value="Secundaria">Secundaria</option>
            <option value="Primaria">Primaria</option>
          </select>
        </label>

        <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 12 }}>
          <span>Grado</span>
          <select
            value={grado}
            onChange={(e) => setGrado(Number(e.target.value))}
            style={{
              height: 40,
              padding: "0 12px",
              borderRadius: 10,
              border: "1px solid var(--border-input)",
              backgroundColor: "var(--bg-surface)",
              color: "var(--text-main)",
            }}
          >
            {GRADOS_POR_NIVEL[nivel].map((g) => (
              <option key={g} value={g}>
                {g}.°
              </option>
            ))}
          </select>
        </label>
      </div>

      <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
        <button
          type="button"
          onClick={onCerrar}
          style={{
            height: 36,
            padding: "0 14px",
            border: "1px solid var(--color-primary)",
            borderRadius: "var(--radius-pill)",
            backgroundColor: "var(--bg-surface)",
            color: "var(--color-primary)",
            fontWeight: 600,
            cursor: "pointer",
          }}
        >
          Cancelar
        </button>
        <button
          type="button"
          disabled={registrarMutation.isPending}
          onClick={() => void manejarEnviar()}
          style={{
            height: 36,
            padding: "0 16px",
            border: "none",
            borderRadius: "var(--radius-pill)",
            backgroundColor: "var(--color-primary)",
            color: "#FFFFFF",
            fontWeight: 600,
            cursor: "pointer",
          }}
        >
          Registrar matrícula
        </button>
      </div>
    </section>
  );
}
