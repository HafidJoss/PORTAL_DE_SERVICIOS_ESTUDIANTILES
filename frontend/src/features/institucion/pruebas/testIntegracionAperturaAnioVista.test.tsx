// Spec: plataforma-web · Requirement: Estado vacío guiado en el Portal de Administración sin año lectivo (RC01, AC07)
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, describe, expect, it } from "vitest";

import type { AnioLectivoCreateIn, ListaTrimestresOut } from "../../../api/generated/model";
import { TrimestresAdminVista } from "../vistas/trimestresAdminVista";

const SIN_ANIO = {
  type: "https://portal.mariscal.edu.pe/problemas/sin-anio-lectivo",
  title: "Sin año lectivo vigente",
  status: 404,
  detail: "No existe un año lectivo vigente.",
};

function listaAperturada(cuerpo: AnioLectivoCreateIn): ListaTrimestresOut {
  const nombres = ["I Trimestre", "II Trimestre", "III Trimestre"];
  return {
    anio_lectivo: cuerpo.anio,
    trimestre_actual_corto: "I",
    trimestres: cuerpo.trimestres.map((t) => ({
      id: t.numero,
      nombre: nombres[t.numero - 1],
      nombre_corto: ["I", "II", "III"][t.numero - 1],
      fechas: `${t.fecha_inicio} – ${t.fecha_fin}`,
      fecha_inicio: t.fecha_inicio,
      fecha_fin: t.fecha_fin,
      estado: "Aperturado",
      libreta_publicada: false,
      reabierto: false,
      siguiente_hito: `Trimestre ${t.numero}: pendiente iniciar evaluación`,
      secciones_pendientes_cierre: 0,
      version: 1,
    })),
  };
}

const server = setupServer();

beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

function renderTrimestres() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <TrimestresAdminVista />
    </QueryClientProvider>,
  );
}

async function completarAnio(usuario: ReturnType<typeof userEvent.setup>, anio: string) {
  const campoAnio = await screen.findByLabelText("Año lectivo");
  await usuario.clear(campoAnio);
  await usuario.type(campoAnio, anio);
}

describe("Apertura del año lectivo en Año y trimestres", () => {
  it("sin año vigente muestra el formulario y al confirmar muestra los tres trimestres Aperturado", async () => {
    let abierto: ListaTrimestresOut | null = null;
    let recibido: AnioLectivoCreateIn | null = null;
    server.use(
      http.get("*/api/v1/institucion/trimestres", () =>
        abierto ? HttpResponse.json(abierto) : HttpResponse.json(SIN_ANIO, { status: 404 }),
      ),
      http.get("*/api/v1/institucion/tablero-admin", () => HttpResponse.json(SIN_ANIO, { status: 404 })),
      http.post("*/api/v1/institucion/anios-lectivos", async ({ request }) => {
        recibido = (await request.json()) as AnioLectivoCreateIn;
        abierto = listaAperturada(recibido);
        return HttpResponse.json(abierto, { status: 201 });
      }),
    );
    const usuario = userEvent.setup();
    renderTrimestres();

    expect(await screen.findByRole("heading", { name: "Abrir año lectivo" })).toBeInTheDocument();
    await completarAnio(usuario, "2026");
    await usuario.click(screen.getByRole("button", { name: "Abrir año lectivo" }));

    expect(await screen.findAllByText("Aperturado")).not.toHaveLength(0);
    expect(screen.getByText("II Trimestre")).toBeInTheDocument();
    expect(recibido).toEqual({
      anio: 2026,
      trimestres: [
        { numero: 1, fecha_inicio: "2026-03-02", fecha_fin: "2026-05-29" },
        { numero: 2, fecha_inicio: "2026-06-08", fecha_fin: "2026-09-11" },
        { numero: 3, fecha_inicio: "2026-09-21", fecha_fin: "2026-12-18" },
      ],
    });
  });

  it("muestra el 422 junto al trimestre señalado y conserva los datos ingresados", async () => {
    server.use(
      http.get("*/api/v1/institucion/trimestres", () => HttpResponse.json(SIN_ANIO, { status: 404 })),
      http.post("*/api/v1/institucion/anios-lectivos", () =>
        HttpResponse.json(
          {
            type: "https://portal.mariscal.edu.pe/problemas/validacion",
            title: "Datos de catálogo inválidos",
            status: 422,
            detail: "II Trimestre: debe empezar después del I Trimestre (termina el 2026-05-29).",
          },
          { status: 422 },
        ),
      ),
    );
    const usuario = userEvent.setup();
    renderTrimestres();

    await completarAnio(usuario, "2026");
    const inicioII = screen.getByLabelText("Inicio del II Trimestre");
    await usuario.clear(inicioII);
    await usuario.type(inicioII, "2026-05-20");
    await usuario.click(screen.getByRole("button", { name: "Abrir año lectivo" }));

    const grupoII = screen.getByRole("group", { name: "II Trimestre" });
    expect(await within(grupoII).findByRole("alert")).toHaveTextContent("debe empezar después del I Trimestre");
    expect(screen.getByLabelText("Inicio del II Trimestre")).toHaveValue("2026-05-20");
    expect(screen.getByLabelText("Año lectivo")).toHaveValue(2026);
  });
});
