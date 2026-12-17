// Spec: plataforma-web · Requirement: Matrícula y vínculos desde Cuentas y roles (RF21, AC07)
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { MemoryRouter } from "react-router-dom";
import { afterAll, afterEach, beforeAll, describe, expect, it } from "vitest";

import type { CuentaPersonaOut, EstudiantesSinMatriculaOut } from "../../../api/generated/model";
import { CuentasAdminVista } from "../vistas/cuentasAdminVista";

const server = setupServer();
beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

function renderCuentas(ruta = "/cuentas") {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter
        initialEntries={[ruta]}
        future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
      >
        <CuentasAdminVista />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("CuentasAdminVista · Matricular estudiante", () => {
  it("muestra insignia Sin matrícula 2026, reporta 409 junto al código y quita la insignia al matricular", async () => {
    const cuentas: CuentaPersonaOut[] = [
      {
        id: "p-ana",
        nombre: "Ana Alumna Uno",
        dni: "75000301",
        rol: "Estudiante",
        estado: "pendiente",
        ultimo_acceso: "—",
        extra: "",
        codigo_siagie: null,
      },
      {
        id: "p-luis",
        nombre: "Luis Ya Matriculado",
        dni: "72458193",
        rol: "Estudiante",
        estado: "activa",
        ultimo_acceso: "Hoy, 08:00",
        extra: " · 3.° B",
        codigo_siagie: "05123487210042",
      },
    ];
    let sinMatricula: EstudiantesSinMatriculaOut = {
      total: 1,
      anio: 2026,
      estudiantes: [
        { persona_id: "p-ana", nombre: "Ana Alumna Uno", dni: "75000301", codigo_siagie: null },
      ],
    };

    server.use(
      http.get("*/api/v1/personas/cuentas", () =>
        HttpResponse.json({
          total: cuentas.length,
          activas: 1,
          pendientes: 1,
          bloqueadas: 0,
          cuentas,
        }),
      ),
      http.get("*/api/v1/matriculas/sin-matricula", () => HttpResponse.json(sinMatricula)),
      http.post("*/api/v1/matriculas/matriculas", async ({ request }) => {
        const body = (await request.json()) as {
          persona_id: string;
          codigo_siagie: string;
          nivel: string;
          grado: number;
        };
        if (body.codigo_siagie === "05123487210042") {
          return HttpResponse.json(
            {
              type: "https://portal.mariscal.edu.pe/problemas/conflicto-estado",
              title: "Conflicto en la ficha del estudiante",
              status: 409,
              detail: "El código SIAGIE 05123487210042 ya pertenece a otro estudiante.",
            },
            { status: 409 },
          );
        }
        cuentas[0] = {
          ...cuentas[0],
          codigo_siagie: body.codigo_siagie,
          extra: ` · Sin sección · ${body.grado}.° de ${body.nivel}`,
        };
        sinMatricula = { total: 0, anio: 2026, estudiantes: [] };
        return HttpResponse.json(
          {
            id: "est-ana",
            nombre: "Ana Alumna Uno",
            codigo: body.codigo_siagie,
            nivel: body.nivel,
            grado: body.grado,
            nota: `Va a ${body.grado}.° de ${body.nivel}`,
          },
          { status: 201 },
        );
      }),
    );

    const user = userEvent.setup();
    renderCuentas();

    expect(await screen.findByText("Ana Alumna Uno")).toBeInTheDocument();
    expect(screen.getByText("Sin matrícula 2026")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Matricular a Ana Alumna Uno/i }));

    const campoCodigo = screen.getByLabelText("Código SIAGIE (14 dígitos)");
    const campoConfirmar = screen.getByLabelText("Confirmar código SIAGIE");

    // Intento con código duplicado -> 409 junto al campo conservando datos
    await user.type(campoCodigo, "05123487210042");
    await user.type(campoConfirmar, "05123487210042");
    await user.click(screen.getByRole("button", { name: "Registrar matrícula" }));

    expect(
      await screen.findByText(/El código SIAGIE 05123487210042 ya pertenece a otro estudiante/i),
    ).toBeInTheDocument();
    expect(campoCodigo).toHaveValue("05123487210042");

    // Corrige código y matricula con éxito -> desaparece la insignia Sin matrícula 2026
    await user.clear(campoCodigo);
    await user.type(campoCodigo, "05123487210301");
    await user.clear(campoConfirmar);
    await user.type(campoConfirmar, "05123487210301");
    await user.click(screen.getByRole("button", { name: "Registrar matrícula" }));

    await waitFor(() => {
      expect(screen.queryByText("Sin matrícula 2026")).not.toBeInTheDocument();
    });
    expect(screen.getByText(/Sin sección · 1\.° de Secundaria/i)).toBeInTheDocument();
  });

  it("con ?filtro=sin-matricula abre filtrado en Estudiante y solo muestra cuentas sin matrícula", async () => {
    const cuentas: CuentaPersonaOut[] = [
      { id: "p-ana", nombre: "Ana Alumna Uno", dni: "75000301", rol: "Estudiante", estado: "pendiente", ultimo_acceso: "—", extra: "", codigo_siagie: null },
      { id: "p-luis", nombre: "Luis Ya Matriculado", dni: "72458193", rol: "Estudiante", estado: "activa", ultimo_acceso: "Hoy, 08:00", extra: " · 3.° B", codigo_siagie: "05123487210042" },
    ];
    server.use(
      http.get("*/api/v1/personas/cuentas", () =>
        HttpResponse.json({ total: 2, activas: 1, pendientes: 1, bloqueadas: 0, cuentas }),
      ),
      http.get("*/api/v1/matriculas/sin-matricula", () =>
        HttpResponse.json({
          total: 1,
          anio: 2026,
          estudiantes: [{ persona_id: "p-ana", nombre: "Ana Alumna Uno", dni: "75000301", codigo_siagie: null }],
        }),
      ),
    );

    renderCuentas("/cuentas?filtro=sin-matricula");

    expect(await screen.findByText("Ana Alumna Uno")).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Ver todas las cuentas" })).toBeInTheDocument();
    expect(screen.queryByText("Luis Ya Matriculado")).not.toBeInTheDocument();
  });
});
