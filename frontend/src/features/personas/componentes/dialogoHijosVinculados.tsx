import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Search, Trash2, UserCheck, X } from "lucide-react";

import { ProblemDetailError } from "../../../api/clienteHttp";
import {
  getListarVinculosApoderadoApiV1PersonasCuentasCuentaIdVinculosGetQueryKey,
  useCrearVinculoApoderadoApiV1PersonasCuentasCuentaIdVinculosPost,
  useEliminarVinculoApoderadoApiV1PersonasCuentasCuentaIdVinculosEstudiantePersonaIdDelete,
  useListarVinculosApoderadoApiV1PersonasCuentasCuentaIdVinculosGet,
} from "../../../api/generated/personas/personas";
import type { CuentaPersonaOut } from "../../../api/generated/model";

interface DialogoHijosVinculadosProps {
  apoderado: CuentaPersonaOut;
  estudiantes: CuentaPersonaOut[];
  onCerrar: () => void;
  onCambio: () => Promise<void> | void;
}

const PARENTESCOS_SUGERIDOS = ["Padre", "Madre", "Abuelo/a", "Tío/a", "Otro"] as const;

export function DialogoHijosVinculados({
  apoderado,
  estudiantes,
  onCerrar,
  onCambio,
}: DialogoHijosVinculadosProps) {
  const queryClient = useQueryClient();
  const [busqueda, setBusqueda] = useState("");
  const [estudianteSeleccionadoId, setEstudianteSeleccionadoId] = useState("");
  const [parentesco, setParentesco] = useState<string>("Padre");
  const [parentescoOtro, setParentescoOtro] = useState("");
  const [esPrincipal, setEsPrincipal] = useState(false);
  const [confirmandoBajaId, setConfirmandoBajaId] = useState<string | null>(null);
  const [errorAccion, setErrorAccion] = useState("");

  const consultaVinculos = useListarVinculosApoderadoApiV1PersonasCuentasCuentaIdVinculosGet(
    apoderado.id,
  );
  const crearMutation = useCrearVinculoApoderadoApiV1PersonasCuentasCuentaIdVinculosPost();
  const eliminarMutation =
    useEliminarVinculoApoderadoApiV1PersonasCuentasCuentaIdVinculosEstudiantePersonaIdDelete();

  const vinculos = consultaVinculos.data?.status === 200 ? consultaVinculos.data.data.vinculos : [];
  const vinculadosIds = new Set(vinculos.map((v) => v.estudiante_persona_id));

  const textoBusqueda = busqueda.trim().toLowerCase();
  const estudiantesFiltrados = estudiantes.filter(
    (e) =>
      !textoBusqueda ||
      e.nombre.toLowerCase().includes(textoBusqueda) ||
      e.dni.includes(textoBusqueda) ||
      (e.codigo_siagie ?? "").includes(textoBusqueda),
  );

  async function refrescarVinculos() {
    await queryClient.invalidateQueries({
      queryKey: getListarVinculosApoderadoApiV1PersonasCuentasCuentaIdVinculosGetQueryKey(
        apoderado.id,
      ),
    });
    await onCambio();
  }

  async function manejarVincular() {
    setErrorAccion("");
    const parentescoFinal = parentesco === "Otro" ? parentescoOtro.trim() || "Otro" : parentesco;
    if (!estudianteSeleccionadoId) {
      setErrorAccion("Selecciona primero un estudiante con ficha registrada.");
      return;
    }
    try {
      const resp = await crearMutation.mutateAsync({
        cuentaId: apoderado.id,
        data: {
          estudiante_persona_id: estudianteSeleccionadoId,
          parentesco: parentescoFinal,
          es_principal: esPrincipal,
        },
      });
      if (resp.status === 201) {
        setEstudianteSeleccionadoId("");
        setEsPrincipal(false);
        setParentescoOtro("");
        await refrescarVinculos();
      }
    } catch (err) {
      setErrorAccion(
        err instanceof ProblemDetailError
          ? err.detail || err.title
          : "No se pudo registrar el vínculo.",
      );
    }
  }

  async function manejarDesvincular(estudiantePersonaId: string) {
    setErrorAccion("");
    try {
      await eliminarMutation.mutateAsync({
        cuentaId: apoderado.id,
        estudiantePersonaId,
      });
      setConfirmandoBajaId(null);
      await refrescarVinculos();
    } catch (err) {
      setErrorAccion(
        err instanceof ProblemDetailError
          ? err.detail || err.title
          : "No se pudo quitar el vínculo.",
      );
    }
  }

  return (
    <section
      role="dialog"
      aria-label={`Hijos vinculados de ${apoderado.nombre}`}
      style={{
        backgroundColor: "var(--bg-surface)",
        border: "1px solid var(--color-primary)",
        borderRadius: "var(--radius-xl)",
        padding: 20,
        display: "flex",
        flexDirection: "column",
        gap: 16,
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
        <div>
          <h3 style={{ margin: 0, fontFamily: "var(--font-heading)", fontSize: 16 }}>
            Hijos vinculados · {apoderado.nombre}
          </h3>
          <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 2 }}>
            DNI {apoderado.dni} · El apoderado verá solo a los menores vinculados aquí.
          </div>
        </div>
        <button
          type="button"
          aria-label="Cerrar diálogo de hijos vinculados"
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

      {errorAccion ? (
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
          {errorAccion}
        </div>
      ) : null}

      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        <div style={{ fontSize: 12, fontWeight: 600, color: "var(--text-secondary)" }}>
          Vínculos activos ({vinculos.length})
        </div>
        {vinculos.length === 0 ? (
          <div
            style={{
              padding: "12px 14px",
              borderRadius: 12,
              backgroundColor: "var(--bg-subtle)",
              fontSize: 13,
              color: "var(--text-muted)",
            }}
          >
            Este apoderado aún no tiene estudiantes vinculados.
          </div>
        ) : (
          vinculos.map((v) => (
            <div
              key={v.estudiante_persona_id}
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                gap: 10,
                padding: "10px 14px",
                borderRadius: 12,
                border: "1px solid var(--border-subtle)",
                flexWrap: "wrap",
              }}
            >
              <div>
                <div style={{ fontSize: 13, fontWeight: 600 }}>{v.nombre}</div>
                <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                  DNI {v.dni} · SIAGIE {v.codigo_siagie} ·{" "}
                  {v.es_principal ? `${v.parentesco} · Principal` : v.parentesco}
                </div>
              </div>
              {confirmandoBajaId === v.estudiante_persona_id ? (
                <div style={{ display: "inline-flex", gap: 6, alignItems: "center" }}>
                  <span style={{ fontSize: 12, color: "#991B1B" }}>¿Quitar acceso?</span>
                  <button
                    type="button"
                    disabled={eliminarMutation.isPending}
                    onClick={() => void manejarDesvincular(v.estudiante_persona_id)}
                    style={{
                      height: 30,
                      padding: "0 12px",
                      border: "none",
                      borderRadius: "var(--radius-pill)",
                      backgroundColor: "#DC2626",
                      color: "#FFFFFF",
                      fontSize: 12,
                      fontWeight: 600,
                      cursor: "pointer",
                    }}
                  >
                    Confirmar desvinculación
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirmandoBajaId(null)}
                    style={{
                      height: 30,
                      padding: "0 10px",
                      border: "1px solid var(--border-subtle)",
                      borderRadius: "var(--radius-pill)",
                      backgroundColor: "var(--bg-surface)",
                      fontSize: 12,
                      cursor: "pointer",
                    }}
                  >
                    Cancelar
                  </button>
                </div>
              ) : (
                <button
                  type="button"
                  aria-label={`Quitar vínculo con ${v.nombre}`}
                  onClick={() => setConfirmandoBajaId(v.estudiante_persona_id)}
                  style={{
                    height: 30,
                    padding: "0 12px",
                    border: "1px solid #FECACA",
                    borderRadius: "var(--radius-pill)",
                    backgroundColor: "#FEF2F2",
                    color: "#991B1B",
                    fontSize: 12,
                    fontWeight: 600,
                    cursor: "pointer",
                    display: "inline-flex",
                    alignItems: "center",
                    gap: 4,
                  }}
                >
                  <Trash2 size={13} /> Quitar
                </button>
              )}
            </div>
          ))
        )}
      </div>

      <div
        style={{
          borderTop: "1px solid var(--border-subtle)",
          paddingTop: 14,
          display: "flex",
          flexDirection: "column",
          gap: 10,
        }}
      >
        <div style={{ fontSize: 12, fontWeight: 600, color: "var(--text-secondary)" }}>
          Agregar estudiante
        </div>

        <label style={{ position: "relative", display: "block" }}>
          <Search
            size={14}
            style={{
              position: "absolute",
              left: 12,
              top: "50%",
              transform: "translateY(-50%)",
              color: "var(--text-muted)",
            }}
          />
          <input
            type="search"
            aria-label="Buscar estudiante para vincular"
            value={busqueda}
            onChange={(e) => setBusqueda(e.target.value)}
            placeholder="Buscar estudiante por nombre, DNI o código SIAGIE..."
            style={{
              width: "100%",
              height: 38,
              padding: "0 12px 0 34px",
              borderRadius: 10,
              border: "1px solid var(--border-input)",
              backgroundColor: "var(--bg-surface)",
              color: "var(--text-main)",
              fontSize: 13,
            }}
          />
        </label>

        <div
          style={{
            maxHeight: 190,
            overflowY: "auto",
            border: "1px solid var(--border-subtle)",
            borderRadius: 12,
          }}
        >
          {estudiantesFiltrados.length === 0 ? (
            <div style={{ padding: 14, fontSize: 13, color: "var(--text-muted)" }}>
              No hay cuentas con rol Estudiante que coincidan.
            </div>
          ) : (
            estudiantesFiltrados.map((est) => {
              const sinFicha = !est.codigo_siagie;
              const yaVinculado = vinculadosIds.has(est.id);
              const deshabilitado = sinFicha || yaVinculado;
              const seleccionado = estudianteSeleccionadoId === est.id;
              return (
                <div
                  key={est.id}
                  style={{
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    gap: 10,
                    padding: "8px 12px",
                    borderBottom: "1px solid var(--border-subtle)",
                    backgroundColor: seleccionado ? "var(--color-primary-light)" : "transparent",
                    opacity: deshabilitado ? 0.65 : 1,
                  }}
                >
                  <div>
                    <div style={{ fontSize: 13, fontWeight: 500 }}>{est.nombre}</div>
                    <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                      DNI {est.dni}
                      {est.codigo_siagie ? ` · SIAGIE ${est.codigo_siagie}` : ""}
                      {sinFicha ? " · Primero registra su matrícula" : ""}
                      {yaVinculado ? " · Ya vinculado" : ""}
                    </div>
                  </div>
                  <button
                    type="button"
                    aria-label={`Seleccionar a ${est.nombre}`}
                    disabled={deshabilitado}
                    onClick={() => setEstudianteSeleccionadoId(est.id)}
                    style={{
                      height: 30,
                      padding: "0 12px",
                      border: seleccionado
                        ? "1px solid var(--color-primary)"
                        : "1px solid var(--border-subtle)",
                      borderRadius: "var(--radius-pill)",
                      backgroundColor: seleccionado ? "var(--color-primary)" : "var(--bg-surface)",
                      color: seleccionado ? "#FFFFFF" : "var(--text-main)",
                      fontSize: 12,
                      fontWeight: 600,
                      cursor: deshabilitado ? "not-allowed" : "pointer",
                    }}
                  >
                    {sinFicha
                      ? "Primero registra su matrícula"
                      : yaVinculado
                        ? "Vinculado"
                        : seleccionado
                          ? "Seleccionado"
                          : "Elegir"}
                  </button>
                </div>
              );
            })
          )}
        </div>

        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))",
            gap: 10,
            alignItems: "end",
          }}
        >
          <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 12 }}>
            <span>Parentesco</span>
            <select
              value={parentesco}
              onChange={(e) => setParentesco(e.target.value)}
              style={{
                height: 38,
                padding: "0 10px",
                borderRadius: 10,
                border: "1px solid var(--border-input)",
                backgroundColor: "var(--bg-surface)",
                color: "var(--text-main)",
              }}
            >
              {PARENTESCOS_SUGERIDOS.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </label>

          {parentesco === "Otro" ? (
            <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 12 }}>
              <span>Especificar parentesco</span>
              <input
                type="text"
                maxLength={40}
                value={parentescoOtro}
                onChange={(e) => setParentescoOtro(e.target.value)}
                placeholder="Ej. Hermano mayor"
                style={{
                  height: 38,
                  padding: "0 10px",
                  borderRadius: 10,
                  border: "1px solid var(--border-input)",
                  backgroundColor: "var(--bg-surface)",
                  color: "var(--text-main)",
                }}
              />
            </label>
          ) : null}

          <label
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 8,
              height: 38,
              fontSize: 13,
              cursor: "pointer",
            }}
          >
            <input
              type="checkbox"
              checked={esPrincipal}
              onChange={(e) => setEsPrincipal(e.target.checked)}
            />
            <span>Apoderado principal</span>
          </label>

          <button
            type="button"
            disabled={!estudianteSeleccionadoId || crearMutation.isPending}
            onClick={() => void manejarVincular()}
            style={{
              height: 38,
              padding: "0 16px",
              border: "none",
              borderRadius: "var(--radius-pill)",
              backgroundColor: estudianteSeleccionadoId ? "var(--color-primary)" : "#E2E8F0",
              color: estudianteSeleccionadoId ? "#FFFFFF" : "#64748B",
              fontWeight: 600,
              fontSize: 13,
              cursor: estudianteSeleccionadoId ? "pointer" : "not-allowed",
              display: "inline-flex",
              alignItems: "center",
              justifyContent: "center",
              gap: 6,
            }}
          >
            <UserCheck size={15} /> Vincular hijo
          </button>
        </div>
      </div>
    </section>
  );
}
