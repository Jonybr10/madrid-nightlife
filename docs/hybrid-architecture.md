# AAA · Arquitectura híbrida de coste incremental cero

## Separación de responsabilidades

- **GitHub Pages** sirve el catálogo público (Madrid, Worldwide, DICE, relaciones artista-evento, HYPE, IMPACT y fuentes musicales). No requiere autenticación ni una API Supabase. Se conservan el pipeline y horario existentes.
- **Supabase Free** conserva exclusivamente la identidad, preferencias vinculadas a cuenta y Command Center privado. No se mueve ningún registro de usuario ni se cambia esquema, rol, política RLS, configuración OAuth, plan o medio de pago. La configuración de identidad conserva su bloqueo previo de lanzamiento.
- **Navegador**: lista cerrada de JSON públicos del mismo origen; petición sin credenciales, con timeout de 8 s. Si falla, usa únicamente una versión validada guardada hasta 7 días y muestra fecha de recuperación, no fecha de verificación del evento. Sin copia válida, Madrid recupera la edición incorporada y las fuentes faltantes quedan explícitas. El índice de relaciones se reconstruye de los catálogos disponibles si hay alguna fuente degradada. No se garantiza funcionamiento con la página inicial inaccesible ni mapa offline.
- **Privado**: transporte separado, sin caché de respuestas, sin cola de mutaciones, sin repetición automática incorporada; respeta Retry-After (mínimo una hora para 429) en la misma pestaña mediante un único timestamp. La autorización del servidor y los flags existentes siguen siendo obligatorios. Un fallo de escritura no confirma que la operación no se haya aplicado: verificar antes de volver a intentarla. El Command Center mantiene la importación local exclusivamente loopback, en memoria y explícita.
- **MacBook de Jonathan**: destino de backup privado, no GitHub ni Pages. No se utiliza la caché de protocolos del Hub para almacenar datos de cuentas. No se añade cron ni automatización.

## Backup y recuperación privada (pendiente de ejecución en el Mac autorizado)

1. Verificar que FileVault está activo y que el equipo/usuario es el autorizado. No usar terminal de nube ni carpeta sincronizada. En el repositorio público, consultar únicamente las migraciones existentes; ningún dump debe guardarse allí.
2. Con la CLI Supabase ya autenticada en el Mac, consultar `supabase --version` y `supabase db dump --help`. Confirmar proyecto exacto `eqmxqgctdfzrbvsqenuo`, organización Free y conexión al proyecto existente. No introducir contraseñas/tokens en el Hub, el historial del shell, el comando ni un archivo del repo.
3. En una carpeta privada bajo HOME (umask 077; permisos 0700), exportar esquema, roles y datos con la CLI instalada de acuerdo con su ayuda y la guía oficial de backups. En versiones actuales: `supabase db dump --remote=eqmxqgctdfzrbvsqenuo -f schema.sql`; repetir con `--role-only -f roles.sql` y `--data-only --use-copy -f data.sql` desde esa carpeta **solo** si la versión instalada soporta esos flags. No iniciar los tres en paralelo. Comprobar qué esquemas administrados y objetos de Storage están excluidos, y documentar cómo se recuperan; no considerar el dump completo solo por contener tablas públicas. Si la CLI solicita autenticar, hacerlo de forma privada en el Mac.
4. Verificar que cada archivo es no vacío, calcular SHA-256 con `shasum -a 256`, registrar versión, fecha UTC, proyecto y cobertura sin publicar contenido. Mantener al menos dos generaciones en disco protegido (espacio disponible verificado); no subir a GitHub, Drive público, logs o artefactos Actions. Si falta un componente, marcar copia parcial.
5. Validar restauración en PostgreSQL/Supabase local aislado y comprobar datos, RLS, funciones e identidad sin exponer información real. No crear proyecto o rama remota ni tocar producción con el dump; no probar restauración destructiva sobre producción.
6. Si Supabase se pausa otra vez, confirmar plan y cupo gratuitos; recuperar desde el panel del proyecto existente. Verificar consultas privadas con propietario y no propietario. No generar tráfico artificial para evitar el pausa automática, ni contratar Pro.

Referencias: https://supabase.com/docs/guides/platform/free-project-pausing · https://supabase.com/docs/guides/platform/backups · https://supabase.com/docs/reference/javascript/initializing

## Validación de publicación

`node --test scripts/test-hybrid.cjs` (datos reales del repo y fallos simulados; cero llamadas externas).
`node scripts/test-command-center.cjs` y `node scripts/zero-cost-audit.cjs`.

El workflow Pages ya existente incorpora estas comprobaciones y una lista explícita de ficheros públicos. Antes de activar la publicación en main, verificar control de gasto y capacidad de artefactos conforme a `scripts/zero_cost_guard.js`; no se confunde el plan Free con conciliación de facturación. Comprobar el sitio tras el despliegue. El backup Mac y la prueba real OAuth siguen siendo tareas separadas; no se certifican con mocks.
