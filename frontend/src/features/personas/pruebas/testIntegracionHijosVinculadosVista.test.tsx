// Spec: plataforma-web · Requirement: Gestión de hijos vinculados de un apoderado desde Cuentas (RF04, AC07)
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { MemoryRouter } from "react-router-dom";
import { afterAll, afterEach, beforeAll, describe, expect, it } from "vitest";

import type { CuentaPersonaOut, VinculosApoderadoOut } from "../../../api/generated/model";
import { CuentasAdminVista } from "../vistas/cuentasAdminVista";

const server = setupServer();
beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

function renderCuentas() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter
        initialEntries={["/cuentas"]}
        future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
      >
        <CuentasAdminVista />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("CuentasAdminVista · Hijos vinculados", () => {
  it("agrega y quita un hijo con confirmación y deshabilita estudiantes sin ficha", async () => {
    const cuentas: CuentaPersonaOut[] = [
      {
        id: "p-pedro",
        nombre: "Pedro Apoderado Uno",
        dni: "40871301",
        rol: "Apoderado",
        estado: "activa",
        ultimo_acceso: "Hoy, 08:00",
        extra: "",
        codigo_siagie: null,
      },
      {
        id: "p-ana",
        nombre: "Ana Con Ficha",
        dni: "75000301",
        rol: "Estudiante",
        estado: "activa",
        ultimo_acceso: "—",
        extra: " · 1.° A",
        codigo_siagie: "05123487210301",
      },
      {
        id: "p-berta",
        nombre: "Berta Sin Ficha",
        dni: "75000302",
        rol: "Estudiante",
        estado: "pendiente",
        ultimo_acceso: "—",
        extra: "",
        codigo_siagie: null,
      },
    ];

    let estadoVinculos: VinculosApoderadoOut = {
      apoderado_persona_id: "p-pedro",
      apoderado_nombre: "Pedro Apoderado Uno",
      vinculos: [],
    };

    server.use(
      http.get("*/api/v1/personas/cuentas", ({ request }) => {
        const url = new URL(request.url);
        const rol = url.searchParams.get("rol") ?? "Todos";
        const filtradas = cuentas.filter((c) => rol === "Todos" || c.rol === rol);
        return HttpResponse.json({
          total: cuentas.length,
          activas: 2,
          pendientes: 1,
          bloqueadas: 0,
          cuentas: filtradas,
        });
      }),
      http.get("*/api/v1/matriculas/sin-matricula", () =>
        HttpResponse.json({
          total: 1,
          anio: 2026,
          estudiantes: [
            { persona_id: "p-berta", nombre: "Berta Sin Ficha", dni: "75000302", codigo_siagie: null },
          ],
        }),
      ),
      http.get("*/api/v1/personas/cuentas/p-pedro/vinculos", () =>
        HttpResponse.json(estadoVinculos),
      ),
      http.post("*/api/v1/personas/cuentas/p-pedro/vinculos", async ({ request }) => {
        const body = (await request.json()) as {
          estudiante_persona_id: string;
          parentesco: string;
          es_principal: boolean;
        };
        estadoVinculos = {
          ...estadoVinculos,
          vinculos: [
            {
              estudiante_persona_id: body.estudiante_persona_id,
              estudiante_id: "est-ana",
              nombre: "Ana Con Ficha",
              dni: "75000301",
              codigo_siagie: "05123487210301",
              parentesco: body.parentesco,
              es_principal: body.es_principal,
            },
          ],
        };
        return HttpResponse.json(estadoVinculos, { status: 201 });
      }),
      http.delete("*/api/v1/personas/cuentas/p-pedro/vinculos/:estId", () => {
        estadoVinculos = { ...estadoVinculos, vinculos: [] };
        return HttpResponse.json(estadoVinculos);
      }),
    );

    const user = userEvent.setup();
    renderCuentas();

    expect(await screen.findByText("Pedro Apoderado Uno")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Hijos vinculados de Pedro Apoderado Uno/i }));

    // Estudiante sin ficha aparece deshabilitado con "Primero registra su matrícula"
    expect(await screen.findByText("Primero registra su matrícula")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Seleccionar a Berta Sin Ficha/i })).toBeDisabled();

    // Selecciona a Ana Con Ficha, elige parentesco Padre, marca principal y vincula
    await user.click(screen.getByRole("button", { name: /Seleccionar a Ana Con Ficha/i }));
    await user.selectOptions(screen.getByLabelText("Parentesco"), "Padre");
    await user.click(screen.getByLabelText("Apoderado principal"));
    await user.click(screen.getByRole("button", { name: "Vincular hijo" }));

    expect(await screen.findByText(/Padre · Principal/i)).toBeInTheDocument();

    // Quitar vínculo con confirmación
    await user.click(screen.getByRole("button", { name: /Quitar vínculo con Ana Con Ficha/i }));
    await user.click(screen.getByRole("button", { name: /Confirmar desvinculación/i }));

    await waitFor(() => {
      expect(screen.queryByText(/Padre · Principal/i)).not.toBeInTheDocument();
    });
  });
});
