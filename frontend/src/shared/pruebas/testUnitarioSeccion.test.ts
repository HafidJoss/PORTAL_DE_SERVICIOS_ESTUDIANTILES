// Spec: shared · Sigla corta de sección y formato de cantidad de estudiantes
import { describe, expect, it } from "vitest";

import { formatearCantidadEstudiantes, obtenerSiglaSeccion } from "../utilidades/seccion";

describe("seccion", () => {
  it("extrae sigla corta desde el nombre de sección sin exponer UUIDs", () => {
    expect(obtenerSiglaSeccion("3.° B")).toBe("3B");
    expect(obtenerSiglaSeccion("1.° P")).toBe("1P");
    expect(obtenerSiglaSeccion("1.° A")).toBe("1A");
    expect(obtenerSiglaSeccion("5° C")).toBe("5C");
    expect(obtenerSiglaSeccion("2.º D")).toBe("2D");
    expect(obtenerSiglaSeccion("Inicial A")).toBe("INI");
    expect(obtenerSiglaSeccion("")).toBe("SEC");
  });

  it("pluraliza correctamente la cantidad de estudiantes", () => {
    expect(formatearCantidadEstudiantes(0)).toBe("0 estudiantes");
    expect(formatearCantidadEstudiantes(1)).toBe("1 estudiante");
    expect(formatearCantidadEstudiantes(32)).toBe("32 estudiantes");
  });
});
