// Spec: plataforma-web · Requirement: Edición de fechas y activación de áreas en el Portal de Administración (RC01, AC07)
// Spec: institucion · Requirement: Catálogo escolar (Secciones, Asignaturas CNEB, Asignaciones docentes) (RF03, RF18, HU08)
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, describe, expect, it } from "vitest";

import type { AsignaturaCatalogoOut, CatalogoAsignaturasOut } from "../../../api/generated/model";
import { PestanaAsignacionesAdmin } from "../componentes/pestanaAsignacionesAdmin";
import { PestanaAsignaturasAdmin } from "../componentes/pestanaAsignaturasAdmin";
import { CatalogoAdminVista } from "../vistas/catalogoAdminVista";

const server = setupServer();

beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe("CatalogoAdminVista", () => {
  it("opera las pestañas de Secciones, Asignaturas CNEB y Asignaciones docentes", async () => {
    const secciones = [
      {
        id: "S1A",
        nivel: "Secundaria" as const,
        grado: 1,
        letra: "A",
        nombre: "1.° A",
        tutor_id: "per-karen",
        tutor: "Prof. Karen Lozano Bendezú",
        auxiliar_id: "per-hector",
        auxiliar: "Sr. Héctor Palomino Ayala",
        cantidad_estudiantes: 2,
        alerta: null as string | null,
      },
      {
        id: "S1P",
        nivel: "Secundaria" as const,
        grado: 1,
        letra: "P",
        nombre: "1.° P",
        tutor_id: null as string | null,
        tutor: "Sin asignar",
        auxiliar_id: null as string | null,
        auxiliar: "Sin asignar",
        cantidad_estudiantes: 0,
        alerta: null as string | null,
      },
    ];
    let alertaCCSS: string | null = "Titular con licencia del 16 al 27 nov: asigna suplente";
    let suplenteCCSSId: string | null = null;
    let suplenteCCSS = "";
    const payloadsSeccion: Array<Record<string, unknown>> = [];
    const payloadsAsig: Array<Record<string, unknown>> = [];

    server.use(
      http.get("*/api/v1/institucion/secciones", () =>
        HttpResponse.json({
          nivel: "Secundaria",
          grado: 1,
          total_en_nivel: secciones.length,
          secciones,
          letras_disponibles: ["B", "C"],
          docentes_disponibles: [
            { id: "per-julio", nombre: "Prof. Julio Gamboa Rojas", documento_enmascarado: "****7836", estado: "activa" },
            { id: "per-lucia", nombre: "Prof. Lucía Tineo Prado", documento_enmascarado: "****7838", estado: "pendiente" },
          ],
          auxiliares_disponibles: [
            { id: "per-hector", nombre: "Sr. Héctor Palomino Ayala", documento_enmascarado: "****7839", estado: "activa" },
          ],
        }),
      ),
      http.post("*/api/v1/institucion/secciones", async ({ request }) => {
        const body = (await request.json()) as {
          nivel: "Secundaria";
          grado: number;
          letra: string;
          tutor_id: string | null;
          auxiliar_id: string | null;
        };
        payloadsSeccion.push(body);
        const nueva = {
          id: `S${body.grado}${body.letra}`,
          nivel: body.nivel,
          grado: body.grado,
          letra: body.letra,
          nombre: `${body.grado}.° ${body.letra}`,
          tutor_id: body.tutor_id,
          tutor: body.tutor_id === "per-julio" ? "Prof. Julio Gamboa Rojas" : "Prof. Lucía Tineo Prado",
          auxiliar_id: body.auxiliar_id,
          auxiliar: body.auxiliar_id ? "Sr. Héctor Palomino Ayala" : "Sin asignar",
          cantidad_estudiantes: 0,
          alerta: null,
        };
        secciones.push(nueva);
        return HttpResponse.json(nueva, { status: 201 });
      }),
      http.get("*/api/v1/matriculas/sin-seccion", () =>
        HttpResponse.json({ total: 1, estudiantes: [] }),
      ),
      http.get("*/api/v1/matriculas/secciones/:id/estudiantes", ({ params }) =>
        HttpResponse.json({
          seccion_id: String(params.id),
          seccion_nombre: "1.° P",
          nivel: "Secundaria",
          grado: 1,
          total: 0,
          opciones_movimiento: [],
          estudiantes: [],
        }),
      ),
      http.get("*/api/v1/institucion/asignaturas", ({ request }) => {
        const url = new URL(request.url);
        const nivel = url.searchParams.get("nivel") ?? "Secundaria";
        return HttpResponse.json({
          nivel,
          total_asignaturas: 1,
          total_competencias: 2,
          asignaturas: [
            {
              nombre: nivel === "Transversales" ? "Competencias transversales" : "Matemática",
              nivel,
              competencias: [
                { codigo: "C1", descripcion: "Resuelve problemas de cantidad" },
                { codigo: "C2", descripcion: "Gestiona su aprendizaje de manera autónoma" },
              ],
            },
          ],
        });
      }),
      http.get("*/api/v1/institucion/asignaciones", () =>
        HttpResponse.json({
          seccion_id: "S2A",
          seccion_nombre: "2.° A",
          nivel: "Secundaria",
          grado: 2,
          tutor_id: "per-miriam",
          tutor: "Prof. Miriam Huamaní Torres",
          auxiliar_id: "per-hector",
          auxiliar: "Sr. Héctor Palomino Ayala",
          alerta_seccion: null,
          alertas_pendientes: alertaCCSS ? 1 : 0,
          asignaciones: [
            {
              seccion_id: "S2A",
              asignatura: "Ciencias Sociales",
              titular_id: "per-miriam",
              titular: "Prof. Miriam Huamaní Torres",
              suplente_id: suplenteCCSSId,
              suplente: suplenteCCSS,
              alerta: alertaCCSS,
            },
          ],
          docentes_disponibles: [
            { id: "per-miriam", nombre: "Prof. Miriam Huamaní Torres", documento_enmascarado: "****7837", estado: "activa" },
            { id: "per-lucia", nombre: "Prof. Lucía Tineo Prado", documento_enmascarado: "****7838", estado: "pendiente" },
          ],
        }),
      ),
      http.patch("*/api/v1/institucion/asignaciones", async ({ request }) => {
        const body = (await request.json()) as { suplente_id?: string | null };
        payloadsAsig.push(body);
        suplenteCCSSId = body.suplente_id ?? null;
        suplenteCCSS = body.suplente_id === "per-lucia" ? "Prof. Lucía Tineo Prado" : "";
        alertaCCSS = null;
        return HttpResponse.json({
          seccion_id: "S2A",
          asignatura: "Ciencias Sociales",
          titular_id: "per-miriam",
          titular: "Prof. Miriam Huamaní Torres",
          suplente_id: suplenteCCSSId,
          suplente: suplenteCCSS,
          alerta: null,
        });
      }),
    );

    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });
    const user = userEvent.setup();

    render(
      <QueryClientProvider client={qc}>
        <CatalogoAdminVista />
      </QueryClientProvider>,
    );

    // 1) Secciones + crear nueva sección B enviando tutor_id y auxiliar_id
    expect(await screen.findByText("1.° A")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Nueva sección" }));
    await user.click(screen.getByRole("button", { name: /Crear sección 1.° B/i }));
    await waitFor(() => {
      expect(screen.getByText("1.° B")).toBeInTheDocument();
    });
    expect(payloadsSeccion[0]).toMatchObject({
      letra: "B",
      tutor_id: "per-julio",
      auxiliar_id: "per-hector",
    });

    // 2) Pestaña Asignaturas y competencias
    await user.click(screen.getByRole("button", { name: "Asignaturas y competencias" }));
    expect(await screen.findByText("Matemática")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Transversales" }));
    expect(await screen.findByText("Competencias transversales")).toBeInTheDocument();

    // 3) Pestaña Asignaciones docentes y resolver alerta de licencia enviando suplente_id
    await user.click(screen.getByRole("button", { name: "Asignaciones docentes" }));
    expect(await screen.findByText(/Titular con licencia/i)).toBeInTheDocument();
    await user.selectOptions(
      screen.getByLabelText(/Suplente de Ciencias Sociales/i),
      "per-lucia",
    );
    await waitFor(() => {
      expect(screen.queryByText(/Titular con licencia/i)).not.toBeInTheDocument();
    });
    expect(payloadsAsig[0]).toMatchObject({ suplente_id: "per-lucia" });
  });

  it("el interruptor Activa desactiva un área libre y muestra el 409 sin cambiarla si tiene docentes", async () => {
    const areas: AsignaturaCatalogoOut[] = [
      {
        id: "a-mat",
        activa: true,
        nombre: "Matemática",
        nivel: "Secundaria",
        competencias: [{ codigo: "C23", descripcion: "Resuelve problemas de cantidad" }],
      },
      {
        id: "a-ing",
        activa: true,
        nombre: "Inglés como lengua extranjera",
        nivel: "Secundaria",
        competencias: [{ codigo: "C13", descripcion: "Se comunica oralmente en inglés como lengua extranjera" }],
      },
    ];
    const catalogo = (): CatalogoAsignaturasOut => ({
      nivel: "Secundaria",
      total_asignaturas: areas.length,
      total_competencias: 2,
      asignaturas: areas,
    });
    server.use(
      http.get("*/api/v1/institucion/asignaturas", () => HttpResponse.json(catalogo())),
      http.patch("*/api/v1/institucion/asignaturas/:id/activa", async ({ params, request }) => {
        const { activa } = (await request.json()) as { activa: boolean };
        const area = areas.find((a) => a.id === params.id)!;
        if (area.nombre === "Matemática") {
          return HttpResponse.json(
            {
              type: "https://portal.mariscal.edu.pe/problemas/conflicto-estado",
              title: "Área con docentes asignados",
              status: 409,
              detail: "No se puede desactivar Matemática: tiene docentes asignados en 1.° A. Libera esas asignaciones primero.",
            },
            { status: 409 },
          );
        }
        area.activa = activa;
        return HttpResponse.json(area);
      }),
    );
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
    const user = userEvent.setup();
    render(
      <QueryClientProvider client={qc}>
        <PestanaAsignaturasAdmin />
      </QueryClientProvider>,
    );

    const interruptorIngles = await screen.findByRole("switch", { name: "Activa: Inglés como lengua extranjera" });
    expect(interruptorIngles).toBeChecked();
    await user.click(interruptorIngles);
    await waitFor(() => expect(interruptorIngles).not.toBeChecked());
    const tarjetaIngles = interruptorIngles.closest("section")!;
    expect(within(tarjetaIngles).getByText("Inactiva")).toBeInTheDocument();

    const interruptorMat = screen.getByRole("switch", { name: "Activa: Matemática" });
    await user.click(interruptorMat);
    const tarjetaMat = interruptorMat.closest("section")!;
    expect(await within(tarjetaMat).findByRole("alert")).toHaveTextContent("tiene docentes asignados en 1.° A");
    expect(interruptorMat).toBeChecked();
  });

  it("Asignaciones docentes lista las secciones reales del grado y consulta la plana por su id", async () => {
    const seccionesPorGrado: Record<string, { id: string; nombre: string; letra: string }[]> = {
      "Secundaria-1": [{ id: "9f1c-uuid-1a", nombre: "1.° A", letra: "A" }],
      "Secundaria-2": [],
    };
    const consultadas: string[] = [];
    server.use(
      http.get("*/api/v1/institucion/secciones", ({ request }) => {
        const url = new URL(request.url);
        const nivel = url.searchParams.get("nivel") ?? "Secundaria";
        const grado = Number(url.searchParams.get("grado") ?? "1");
        const filas = seccionesPorGrado[`${nivel}-${grado}`] ?? [];
        return HttpResponse.json({
          nivel,
          grado,
          total_en_nivel: filas.length,
          secciones: filas.map((f) => ({
            ...f,
            nivel,
            grado,
            tutor: "Docente Prueba",
            auxiliar: "Auxiliar Prueba",
            cantidad_estudiantes: 0,
          })),
          letras_disponibles: [],
          docentes_disponibles: [],
          auxiliares_disponibles: [],
        });
      }),
      http.get("*/api/v1/institucion/asignaciones", ({ request }) => {
        const seccionId = new URL(request.url).searchParams.get("seccion_id") ?? "";
        consultadas.push(seccionId);
        return HttpResponse.json({
          seccion_id: seccionId,
          seccion_nombre: "1.° A",
          nivel: "Secundaria",
          grado: 1,
          tutor: "Docente Prueba",
          auxiliar: "Auxiliar Prueba",
          alertas_pendientes: 0,
          asignaciones: [
            { seccion_id: seccionId, asignatura: "Matemática", titular: "", suplente: "", alerta: null },
          ],
          docentes_disponibles: [
            { id: "per-doc", nombre: "Docente Prueba", documento_enmascarado: "****1234", estado: "activa" },
          ],
        });
      }),
    );
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const user = userEvent.setup();
    render(
      <QueryClientProvider client={qc}>
        <PestanaAsignacionesAdmin />
      </QueryClientProvider>,
    );

    expect(await screen.findByRole("button", { name: "1.° A" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "2.° B" })).not.toBeInTheDocument();
    expect(await screen.findByLabelText("Titular de Matemática")).toBeInTheDocument();
    expect(consultadas).toContain("9f1c-uuid-1a");
    expect(consultadas).not.toContain("S2A");

    await user.click(screen.getByRole("button", { name: "2.° grado" }));
    expect(await screen.findByText(/No hay secciones en 2.° grado de Secundaria/i)).toBeInTheDocument();
    expect(screen.queryByLabelText("Titular de Matemática")).not.toBeInTheDocument();
  });

  it("distingue homónimos por DNI enmascarado, marca Pendiente de activación, muestra alertas de bloqueado y conserva sección ante 409 por historial", async () => {
    const creadas: Array<Record<string, unknown>> = [];
    server.use(
      http.get("*/api/v1/institucion/secciones", () =>
        HttpResponse.json({
          nivel: "Secundaria",
          grado: 1,
          total_en_nivel: 1,
          secciones: [
            {
              id: "sec-3c",
              nivel: "Secundaria",
              grado: 1,
              letra: "C",
              nombre: "1.° C",
              tutor_id: "per-blq",
              tutor: "Julio Bloqueado",
              auxiliar_id: null,
              auxiliar: "Sin asignar",
              cantidad_estudiantes: 0,
              alerta: "Tutor(a) bloqueado",
            },
          ],
          letras_disponibles: ["D"],
          docentes_disponibles: [
            { id: "per-hom-1", nombre: "Carlos Quispe Ramos", documento_enmascarado: "****2222", estado: "activa" },
            { id: "per-hom-2", nombre: "Carlos Quispe Ramos", documento_enmascarado: "****9999", estado: "pendiente" },
          ],
          auxiliares_disponibles: [
            { id: "per-aux-1", nombre: "Héctor Palomino", documento_enmascarado: "****3333", estado: "activa" },
          ],
        }),
      ),
      http.post("*/api/v1/institucion/secciones", async ({ request }) => {
        const body = (await request.json()) as Record<string, unknown>;
        creadas.push(body);
        return HttpResponse.json(
          {
            id: "sec-1d",
            nivel: "Secundaria",
            grado: 1,
            letra: "D",
            nombre: "1.° D",
            tutor_id: body.tutor_id,
            tutor: "Carlos Quispe Ramos",
            auxiliar_id: body.auxiliar_id,
            auxiliar: "Héctor Palomino",
            cantidad_estudiantes: 0,
            alerta: null,
          },
          { status: 201 },
        );
      }),
      http.delete("*/api/v1/institucion/secciones/sec-3c", () =>
        HttpResponse.json(
          {
            type: "https://portal.mariscal.edu.pe/problemas/conflicto-estado",
            title: "Sección con historial",
            status: 409,
            detail: "La sección tiene historial registrado y no puede eliminarse.",
          },
          { status: 409 },
        ),
      ),
      http.get("*/api/v1/matriculas/sin-seccion", () => HttpResponse.json({ total: 0, estudiantes: [] })),
      http.get("*/api/v1/matriculas/secciones/sec-3c/estudiantes", () =>
        HttpResponse.json({
          seccion_id: "sec-3c",
          seccion_nombre: "1.° C",
          nivel: "Secundaria",
          grado: 1,
          total: 0,
          opciones_movimiento: [],
          estudiantes: [],
        }),
      ),
      http.get("*/api/v1/institucion/asignaciones", () =>
        HttpResponse.json({
          seccion_id: "sec-3c",
          seccion_nombre: "1.° C",
          nivel: "Secundaria",
          grado: 1,
          tutor_id: "per-blq",
          tutor: "Julio Bloqueado",
          auxiliar_id: null,
          auxiliar: "Sin asignar",
          alerta_seccion: "Tutor(a) bloqueado",
          alertas_pendientes: 1,
          asignaciones: [
            {
              seccion_id: "sec-3c",
              asignatura: "Matemática",
              titular_id: "per-blq",
              titular: "Julio Bloqueado",
              suplente_id: null,
              suplente: "",
              alerta: "Docente bloqueado",
            },
          ],
          docentes_disponibles: [
            { id: "per-hom-1", nombre: "Carlos Quispe Ramos", documento_enmascarado: "****2222", estado: "activa" },
            { id: "per-hom-2", nombre: "Carlos Quispe Ramos", documento_enmascarado: "****9999", estado: "pendiente" },
          ],
        }),
      ),
    );

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
    const user = userEvent.setup();
    render(
      <QueryClientProvider client={qc}>
        <CatalogoAdminVista />
      </QueryClientProvider>,
    );

    // Alerta de tutor bloqueado visible en tarjeta de sección
    expect(await screen.findByText("Tutor(a) bloqueado")).toBeInTheDocument();

    // Abrir Nueva sección: homónimos muestran DNI enmascarado y Pendiente de activación
    await user.click(screen.getByRole("button", { name: "Nueva sección" }));
    const selectTutor = screen.getByLabelText(/^Tutor\(a\)$/i);
    expect(within(selectTutor).getByText(/Carlos Quispe Ramos.*\*+2222/i)).toBeInTheDocument();
    expect(
      within(selectTutor).getByText(/Carlos Quispe Ramos.*\*+9999.*Pendiente de activación/i),
    ).toBeInTheDocument();

    await user.selectOptions(selectTutor, "per-hom-2");
    await user.click(screen.getByRole("button", { name: /Crear sección 1\.° D/i }));
    await waitFor(() => expect(creadas).toHaveLength(1));
    expect(creadas[0]).toMatchObject({ tutor_id: "per-hom-2" });

    // Intentar eliminar 1.° C -> API responde 409 historial, se muestra alerta y 1.° C sigue en la lista
    await user.click(screen.getByRole("button", { name: /1\.° C/i }));
    await user.click(screen.getByRole("button", { name: /Eliminar sección/i }));
    await user.click(screen.getByRole("button", { name: /Confirmar eliminación/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/La sección tiene historial/i);
    expect(screen.getByRole("button", { name: /1\.° C/i })).toBeInTheDocument();

    // En Asignaciones docentes se ve la alerta Docente bloqueado
    await user.click(screen.getByRole("button", { name: "Asignaciones docentes" }));
    expect(await screen.findByText("Docente bloqueado")).toBeInTheDocument();
  });
});
