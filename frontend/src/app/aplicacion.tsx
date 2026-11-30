import { Suspense, lazy, useEffect, useState, type ReactNode } from "react";
import { QueryClientProvider, useQueryClient } from "@tanstack/react-query";
import {
  BookOpenCheck,
  CalendarCheck,
  CalendarRange,
  ClipboardList,
  FileSpreadsheet,
  FileText,
  Home,
  Library,
  Mail,
  NotebookPen,
  ScrollText,
  Users,
} from "lucide-react";
import {
  BrowserRouter,
  Navigate,
  Route,
  Routes,
  useLocation,
  useNavigate,
} from "react-router-dom";

import {
  useCerrarSesionApiV1IdentidadLogoutPost,
  useObtenerSesionApiV1IdentidadSesionGet,
} from "../api/generated/identidad/identidad";
import type { UsuarioSesionOut } from "../api/generated/model";
import { setUnauthorizedHandler } from "../api/clienteHttp";
import { MarcoPortal, type ElementoNavPortal } from "../shared/componentes/marcoPortal";
import { resolverHijoActivo } from "../shared/utilidades/sesion";
import { crearClienteConsultas } from "./clienteConsultas";
import { ProveedorTema } from "./proveedorTema";

const AsistenciaVista = lazy(() =>
  import("../features/asistencia/vistas/asistenciaVista").then((m) => ({
    default: m.AsistenciaVista,
  })),
);
const BitacoraAdminVista = lazy(() =>
  import("../features/auditoria/vistas/bitacoraAdminVista").then((m) => ({
    default: m.BitacoraAdminVista,
  })),
);
const CalificacionesVista = lazy(() =>
  import("../features/evaluacion/vistas/calificacionesVista").then((m) => ({
    default: m.CalificacionesVista,
  })),
);
const MensajesDocenteVista = lazy(() =>
  import("../features/evaluacion/vistas/mensajesDocenteVista").then((m) => ({
    default: m.MensajesDocenteVista,
  })),
);
const MensajesVista = lazy(() =>
  import("../features/evaluacion/vistas/mensajesVista").then((m) => ({
    default: m.MensajesVista,
  })),
);
const NotaDelDiaVista = lazy(() =>
  import("../features/evaluacion/vistas/notaDelDiaVista").then((m) => ({
    default: m.NotaDelDiaVista,
  })),
);
const TrabajosVista = lazy(() =>
  import("../features/evaluacion/vistas/trabajosVista").then((m) => ({
    default: m.TrabajosVista,
  })),
);
const ConfiguracionVista = lazy(() =>
  import("../features/identidad/vistas/configuracionVista").then((m) => ({
    default: m.ConfiguracionVista,
  })),
);
const IngresoVista = lazy(() =>
  import("../features/identidad/vistas/ingresoVista").then((m) => ({
    default: m.IngresoVista,
  })),
);
const CatalogoAdminVista = lazy(() =>
  import("../features/institucion/vistas/catalogoAdminVista").then((m) => ({
    default: m.CatalogoAdminVista,
  })),
);
const InicioAdminVista = lazy(() =>
  import("../features/institucion/vistas/inicioAdminVista").then((m) => ({
    default: m.InicioAdminVista,
  })),
);
const TrimestresAdminVista = lazy(() =>
  import("../features/institucion/vistas/trimestresAdminVista").then((m) => ({
    default: m.TrimestresAdminVista,
  })),
);
const PanelNominaSeccionAdmin = lazy(() =>
  import("../features/matriculas/componentes/panelNominaSeccionAdmin").then((m) => ({
    default: m.PanelNominaSeccionAdmin,
  })),
);
const CuentasAdminVista = lazy(() =>
  import("../features/personas/vistas/cuentasAdminVista").then((m) => ({
    default: m.CuentasAdminVista,
  })),
);
const ExportarSiagieVista = lazy(() =>
  import("../features/reportes/vistas/exportarSiagieVista").then((m) => ({
    default: m.ExportarSiagieVista,
  })),
);
const LibretaVista = lazy(() =>
  import("../features/reportes/vistas/libretaVista").then((m) => ({
    default: m.LibretaVista,
  })),
);
const CursoDetalleVista = lazy(() =>
  import("../features/seguimiento/vistas/cursoDetalleVista").then((m) => ({
    default: m.CursoDetalleVista,
  })),
);
const CursoDocenteDetalleVista = lazy(() =>
  import("../features/seguimiento/vistas/cursoDocenteDetalleVista").then((m) => ({
    default: m.CursoDocenteDetalleVista,
  })),
);
const CursosDocenteVista = lazy(() =>
  import("../features/seguimiento/vistas/cursosDocenteVista").then((m) => ({
    default: m.CursosDocenteVista,
  })),
);
const CursosVista = lazy(() =>
  import("../features/seguimiento/vistas/cursosVista").then((m) => ({
    default: m.CursosVista,
  })),
);
const InicioApoderadoVista = lazy(() =>
  import("../features/seguimiento/vistas/inicioApoderadoVista").then((m) => ({
    default: m.InicioApoderadoVista,
  })),
);
const InicioDocenteVista = lazy(() =>
  import("../features/seguimiento/vistas/inicioDocenteVista").then((m) => ({
    default: m.InicioDocenteVista,
  })),
);
const InicioVista = lazy(() =>
  import("../features/seguimiento/vistas/inicioVista").then((m) => ({
    default: m.InicioVista,
  })),
);

const FALLBACK_CARGA_VISTA = (
  <main style={{ padding: 32, textAlign: "center", color: "var(--text-muted)" }}>
    Cargando vista...
  </main>
);

function RequiereSesion({
  children,
}: {
  children: (usuario: UsuarioSesionOut) => ReactNode;
}) {
  const consulta = useObtenerSesionApiV1IdentidadSesionGet({
    query: { retry: false },
  });

  if (consulta.isLoading) {
    return (
      <main style={{ padding: 32, textAlign: "center", color: "var(--text-muted)" }}>
        Cargando sesión...
      </main>
    );
  }

  if (consulta.isError || consulta.data?.status !== 200 || !consulta.data.data.autenticado) {
    return <Navigate to="/ingresar" replace />;
  }

  return <>{children(consulta.data.data.usuario)}</>;
}

const NAV_DOCENTE_ESCRITORIO: readonly ElementoNavPortal[] = [
  { to: "/inicio", label: "Inicio", Icon: Home },
  { to: "/cursos", label: "Mis cursos", Icon: Library },
  { to: "/nota-del-dia", label: "Nota del día", Icon: NotebookPen },
  { to: "/mensajes", label: "Mensajes", Icon: Mail },
  { to: "/siagie", label: "Exportar SIAGIE", Icon: FileSpreadsheet },
];

const NAV_DOCENTE_MOVIL: readonly ElementoNavPortal[] = [
  { to: "/inicio", label: "Inicio", Icon: Home },
  { to: "/cursos", label: "Cursos", Icon: Library },
  { to: "/nota-del-dia", label: "Hoy", Icon: NotebookPen },
  { to: "/mensajes", label: "Mensajes", Icon: Mail },
  { to: "/siagie", label: "SIAGIE", Icon: FileSpreadsheet },
];

const NAV_APODERADO_ESCRITORIO: readonly ElementoNavPortal[] = [
  { to: "/inicio", label: "Inicio", Icon: Home },
  { to: "/cursos", label: "Cursos", Icon: Library },
  { to: "/calificaciones", label: "Calificaciones", Icon: BookOpenCheck },
  { to: "/trabajos", label: "Trabajos", Icon: ClipboardList },
  { to: "/asistencia", label: "Asistencia", Icon: CalendarCheck },
  { to: "/mensajes", label: "Mensajes", Icon: Mail },
  { to: "/libreta", label: "Libreta oficial", Icon: FileText },
];

const NAV_APODERADO_MOVIL: readonly ElementoNavPortal[] = [
  { to: "/inicio", label: "Inicio", Icon: Home },
  { to: "/cursos", label: "Cursos", Icon: Library },
  { to: "/calificaciones", label: "Notas", Icon: BookOpenCheck },
  { to: "/asistencia", label: "Asistencia", Icon: CalendarCheck },
  { to: "/libreta", label: "Libreta", Icon: FileText },
];

const NAV_ADMIN_ESCRITORIO: readonly ElementoNavPortal[] = [
  { to: "/inicio", label: "Inicio", Icon: Home },
  { to: "/trimestres", label: "Año y trimestres", Icon: CalendarRange },
  { to: "/catalogo", label: "Catálogo escolar", Icon: Library },
  { to: "/cuentas", label: "Cuentas y roles", Icon: Users },
  { to: "/bitacora", label: "Bitácora", Icon: ScrollText },
];

const NAV_ADMIN_MOVIL: readonly ElementoNavPortal[] = [
  { to: "/inicio", label: "Inicio", Icon: Home },
  { to: "/trimestres", label: "Trimestres", Icon: CalendarRange },
  { to: "/catalogo", label: "Catálogo", Icon: Library },
  { to: "/cuentas", label: "Cuentas", Icon: Users },
  { to: "/bitacora", label: "Bitácora", Icon: ScrollText },
];

function PortalAutenticado() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const logoutMutation = useCerrarSesionApiV1IdentidadLogoutPost();
  const [hijoSeleccionadoId, setHijoSeleccionadoId] = useState("");

  async function manejarLogout() {
    try {
      await logoutMutation.mutateAsync();
    } finally {
      setHijoSeleccionadoId("");
      queryClient.clear();
      navigate("/ingresar", { replace: true });
    }
  }

  return (
    <RequiereSesion>
      {(usuario) => {
        const nombreCompleto = `${usuario.nombres} ${usuario.apellidos}`.trim();

        if (usuario.rol === "Administrador") {
          return (
            <MarcoPortal
              usuarioNombre={nombreCompleto}
              usuarioDetalle="Administrador del portal"
              subtituloPortal="Portal de Administración"
              navItems={NAV_ADMIN_ESCRITORIO}
              navMovilItems={NAV_ADMIN_MOVIL}
              onLogout={manejarLogout}
              cerrandoSesion={logoutMutation.isPending}
            >
              <Suspense fallback={FALLBACK_CARGA_VISTA}>
                <Routes>
                  <Route path="/inicio" element={<InicioAdminVista />} />
                  <Route path="/trimestres" element={<TrimestresAdminVista />} />
                  <Route
                    path="/catalogo"
                    element={
                      <CatalogoAdminVista
                        renderPanelNomina={(props) => <PanelNominaSeccionAdmin {...props} />}
                      />
                    }
                  />
                  <Route path="/cuentas" element={<CuentasAdminVista />} />
                  <Route path="/bitacora" element={<BitacoraAdminVista />} />
                  <Route
                    path="/configuracion"
                    element={<ConfiguracionVista usuario={usuario} />}
                  />
                  <Route path="*" element={<Navigate to="/inicio" replace />} />
                </Routes>
              </Suspense>
            </MarcoPortal>
          );
        }

        if (usuario.rol === "Docente") {
          const detalleDocente = usuario.especialidad
            ? `${usuario.rol} · ${usuario.especialidad}`
            : usuario.rol;
          return (
            <MarcoPortal
              usuarioNombre={nombreCompleto}
              usuarioDetalle={detalleDocente}
              subtituloPortal="Portal Docente"
              navItems={NAV_DOCENTE_ESCRITORIO}
              navMovilItems={NAV_DOCENTE_MOVIL}
              onLogout={manejarLogout}
              cerrandoSesion={logoutMutation.isPending}
            >
              <Suspense fallback={FALLBACK_CARGA_VISTA}>
                <Routes>
                  <Route path="/inicio" element={<InicioDocenteVista usuario={usuario} />} />
                  <Route path="/cursos" element={<CursosDocenteVista usuario={usuario} />} />
                  <Route
                    path="/cursos/:asignaturaId"
                    element={<CursoDocenteDetalleVista usuario={usuario} />}
                  />
                  <Route
                    path="/nota-del-dia"
                    element={<NotaDelDiaVista usuario={usuario} />}
                  />
                  <Route
                    path="/mensajes"
                    element={<MensajesDocenteVista usuario={usuario} />}
                  />
                  <Route
                    path="/siagie"
                    element={<ExportarSiagieVista usuario={usuario} />}
                  />
                  <Route
                    path="/configuracion"
                    element={<ConfiguracionVista usuario={usuario} />}
                  />
                  <Route path="*" element={<Navigate to="/inicio" replace />} />
                </Routes>
              </Suspense>
            </MarcoPortal>
          );
        }

        if (usuario.rol === "Apoderado") {
          const hijos = usuario.hijos_vinculados ?? [];
          const hijoActivo = resolverHijoActivo(usuario, hijoSeleccionadoId);
          const detalleApoderado =
            hijos.length > 0 ? `Apoderado · ${hijos.length} hijos` : usuario.rol;

          return (
            <MarcoPortal
              usuarioNombre={nombreCompleto}
              usuarioDetalle={detalleApoderado}
              subtituloPortal="Portal de Familias"
              navItems={NAV_APODERADO_ESCRITORIO}
              navMovilItems={NAV_APODERADO_MOVIL}
              selectorContexto={
                hijoActivo
                  ? {
                      etiquetaAccion: "Cambiar de menor",
                      seleccionadoId: hijoActivo.estudiante_id,
                      onSeleccionar: setHijoSeleccionadoId,
                      opciones: hijos.map((h) => ({
                        id: h.estudiante_id,
                        etiqueta: `${h.nombres} ${h.apellidos}`.trim(),
                        detalle: h.grado_seccion,
                        iniciales: h.iniciales,
                      })),
                    }
                  : undefined
              }
              onLogout={manejarLogout}
              cerrandoSesion={logoutMutation.isPending}
            >
              <Suspense fallback={FALLBACK_CARGA_VISTA}>
                <Routes>
                  <Route
                    path="/inicio"
                    element={
                      <InicioApoderadoVista
                        usuario={usuario}
                        hijoActivoId={hijoActivo?.estudiante_id}
                      />
                    }
                  />
                  <Route
                    path="/cursos"
                    element={
                      <CursosVista
                        usuario={usuario}
                        hijoActivoId={hijoActivo?.estudiante_id}
                      />
                    }
                  />
                  <Route
                    path="/cursos/:asignaturaId"
                    element={
                      <CursoDetalleVista
                        usuario={usuario}
                        hijoActivoId={hijoActivo?.estudiante_id}
                      />
                    }
                  />
                  <Route
                    path="/calificaciones"
                    element={
                      <CalificacionesVista
                        usuario={usuario}
                        hijoActivoId={hijoActivo?.estudiante_id}
                      />
                    }
                  />
                  <Route
                    path="/trabajos"
                    element={
                      <TrabajosVista
                        usuario={usuario}
                        hijoActivoId={hijoActivo?.estudiante_id}
                      />
                    }
                  />
                  <Route
                    path="/mensajes"
                    element={
                      <MensajesVista
                        usuario={usuario}
                        hijoActivoId={hijoActivo?.estudiante_id}
                      />
                    }
                  />
                  <Route
                    path="/libreta"
                    element={
                      <LibretaVista
                        usuario={usuario}
                        hijoActivoId={hijoActivo?.estudiante_id}
                      />
                    }
                  />
                  <Route
                    path="/asistencia"
                    element={
                      <AsistenciaVista
                        usuario={usuario}
                        hijoActivoId={hijoActivo?.estudiante_id}
                      />
                    }
                  />
                  <Route
                    path="/configuracion"
                    element={<ConfiguracionVista usuario={usuario} />}
                  />
                  <Route path="*" element={<Navigate to="/inicio" replace />} />
                </Routes>
              </Suspense>
            </MarcoPortal>
          );
        }

        const detalle = usuario.grado_seccion
          ? `${usuario.rol} · ${usuario.grado_seccion}`
          : usuario.rol;

        return (
          <MarcoPortal
            usuarioNombre={nombreCompleto}
            usuarioDetalle={detalle}
            onLogout={manejarLogout}
            cerrandoSesion={logoutMutation.isPending}
          >
            <Suspense fallback={FALLBACK_CARGA_VISTA}>
              <Routes>
                <Route path="/inicio" element={<InicioVista usuario={usuario} />} />
                <Route path="/cursos" element={<CursosVista usuario={usuario} />} />
                <Route
                  path="/cursos/:asignaturaId"
                  element={<CursoDetalleVista usuario={usuario} />}
                />
                <Route
                  path="/calificaciones"
                  element={<CalificacionesVista usuario={usuario} />}
                />
                <Route path="/trabajos" element={<TrabajosVista usuario={usuario} />} />
                <Route path="/asistencia" element={<AsistenciaVista usuario={usuario} />} />
                <Route path="/mensajes" element={<MensajesVista usuario={usuario} />} />
                <Route path="/libreta" element={<LibretaVista usuario={usuario} />} />
                <Route
                  path="/configuracion"
                  element={<ConfiguracionVista usuario={usuario} />}
                />
                <Route path="*" element={<Navigate to="/inicio" replace />} />
              </Routes>
            </Suspense>
          </MarcoPortal>
        );
      }}
    </RequiereSesion>
  );
}

export function RutasApp() {
  const navigate = useNavigate();
  const location = useLocation();
  const queryClient = useQueryClient();

  useEffect(() => {
    setUnauthorizedHandler(() => {
      if (location.pathname !== "/ingresar") {
        queryClient.clear();
        navigate("/ingresar", { replace: true });
      }
    });
    return () => setUnauthorizedHandler(null);
  }, [location.pathname, navigate, queryClient]);

  return (
    <Suspense fallback={FALLBACK_CARGA_VISTA}>
      <Routes>
        <Route path="/ingresar" element={<IngresoVista />} />
        <Route path="/*" element={<PortalAutenticado />} />
      </Routes>
    </Suspense>
  );
}

export function App() {
  const [queryClient] = useState(() => crearClienteConsultas());

  return (
    <QueryClientProvider client={queryClient}>
      <ProveedorTema>
        <BrowserRouter
          future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
        >
          <RutasApp />
        </BrowserRouter>
      </ProveedorTema>
    </QueryClientProvider>
  );
}

export default App;
