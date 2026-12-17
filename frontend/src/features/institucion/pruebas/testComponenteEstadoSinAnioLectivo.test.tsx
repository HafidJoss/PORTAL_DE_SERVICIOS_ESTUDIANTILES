// Spec: plataforma-web · Requirement: Estado vacío guiado en el Portal de Administración sin año lectivo (RC01, AC07)
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";

import { ProblemDetailError } from "../../../api/clienteHttp";
import { EstadoSinAnioLectivo, esErrorSinAnioLectivo } from "../componentes/estadoSinAnioLectivo";

const ERROR_SIN_ANIO = new ProblemDetailError({
  type: "https://portal.mariscal.edu.pe/problemas/sin-anio-lectivo",
  title: "Sin año lectivo vigente",
  status: 404,
  detail: "No existe un año lectivo vigente. El Administrador debe abrirlo primero en «Año y trimestres».",
});

const ERROR_GENERICO = new ProblemDetailError({
  type: "https://portal.mariscal.edu.pe/problemas/no-encontrado",
  title: "Recurso no encontrado",
  status: 404,
  detail: "No existe la sección.",
});

function renderAviso(error: unknown) {
  return render(
    <MemoryRouter>
      <EstadoSinAnioLectivo error={error} />
    </MemoryRouter>,
  );
}

describe("EstadoSinAnioLectivo", () => {
  it("muestra el aviso y el enlace para abrir el año cuando falta el año lectivo", () => {
    renderAviso(ERROR_SIN_ANIO);

    expect(screen.getByRole("status")).toHaveTextContent("No hay un año lectivo vigente");
    expect(screen.getByRole("link", { name: "Abrir año lectivo" })).toHaveAttribute("href", "/trimestres");
  });

  it("no muestra nada con otros errores o sin error", () => {
    const { container, rerender } = renderAviso(ERROR_GENERICO);
    expect(container).toBeEmptyDOMElement();

    rerender(
      <MemoryRouter>
        <EstadoSinAnioLectivo error={null} />
      </MemoryRouter>,
    );
    expect(container).toBeEmptyDOMElement();
  });

  it("reconoce el tipo de problema sin comparar textos", () => {
    expect(esErrorSinAnioLectivo(ERROR_SIN_ANIO)).toBe(true);
    expect(esErrorSinAnioLectivo(ERROR_GENERICO)).toBe(false);
    expect(esErrorSinAnioLectivo(new Error("No hay un año lectivo vigente"))).toBe(false);
  });
});
