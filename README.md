# mcp-clientes

«Conectá con Claude»: el MCP de soporte para clientes de Wansoft. Un cliente conecta su Claude con un solo enlace y desde ahí consulta su base de Odoo en solo lectura, consulta su relación con Wansoft y abre una consulta cuando Claude no resuelve.

El diseño completo, con las decisiones y el paso a paso, está en `wansoft_addons/docs/mcp-soporte-clientes.md`. La API de Wansoft que usa este servidor es el módulo `wansoft_claude_connect` de `wansoft_addons`.

| Carpeta | Qué es | Paso |
|---|---|---|
| `servidor/` | El servidor MCP del cliente, uno por persona (imagen `ghcr.io/wansoft-tech/mcp-cliente`) | 03 (tarea 11393) |
| `intermedio/` | Levanta y elimina los servidores en Easypanel (imagen `ghcr.io/wansoft-tech/mcp-provisioner`) | 06 (tarea 11396) |

## Servidor

Se apoya en [`mcp-server-odoo`](https://pypi.org/project/mcp-server-odoo/) 0.9.0 (licencia MPL 2.0) como dependencia, sin modificar sus archivos. Encima agrega:

- **Perfil y nivel.** `MCP_PERFIL=cliente` (por defecto) con `MCP_NIVEL` `lectura` (por defecto), `escritura` (crear y modificar) o `metodos` (además, ejecutar acciones); borrar, nunca. `MCP_PERFIL=equipo`: todo, borrar incluido, sin herramientas de Wansoft. Lo que el nivel no permite no existe en el servidor.
- **Base detectada.** Si `ODOO_DB` viene vacío o en `auto`, el servidor le pregunta a su Odoo por `/web/database/list` al arrancar, y si hay una sola base usa esa. Odoo.sh responde aunque la lista por XML-RPC esté cerrada.
- **Clave del enlace.** Solo atiende `/<clave>/mcp`. Compara la huella SHA-256 de la clave con `MCP_LINK_SECRET_SHA256` en tiempo constante. Cualquier otra ruta o clave responde 404. `/health` queda abierto y responde `{"status": "ok"}`, sin más datos.
- **El nivel manda, no el entorno.** `ODOO_YOLO` y `ODOO_MCP_ENABLE_METHOD_CALLS` se fijan según el nivel aunque vengan otros valores, y solo quedan las herramientas de la lista de permitidas del nivel (`app.py`).
- **Herramientas de Wansoft**, con prefijo `wansoft_`. No dependen de que la base del cliente responda: si su Odoo está caído, igual puede abrir una consulta.
- **Instrucciones para Claude**, en español (`instrucciones.py`).
- **Sin logs de acceso:** la ruta lleva la clave del enlace.

### Variables de entorno

Las carga el intermedio, una vez por persona.

| Variable | Valor |
|---|---|
| `ODOO_URL`, `ODOO_DB` | Su Odoo |
| `ODOO_USER`, `ODOO_API_KEY` | Su usuario y su clave de API |
| `ODOO_ALLOWED_COMPANIES` | Opcional |
| `ODOO_MCP_ALLOWED_HOSTS` | `c-<id>.mcp.wansoft.tech` |
| `MCP_LINK_SECRET_SHA256` | Huella de la clave del enlace |
| `WANSOFT_API_URL` | `https://<odoo de wansoft>/wansoft/mcp/v1` |
| `WANSOFT_TOKEN` | Token de la conexión |

`ODOO_MCP_HOST` y `ODOO_MCP_PORT` vienen en la imagen: `0.0.0.0` y `8000`.

### Desarrollo

```bash
cd servidor
pip install -e '.[dev]'
pytest -q
```

Los tests no necesitan Odoo: el original conecta recién en la primera llamada a su base, y Wansoft se simula con un servidor local.

### Publicar una imagen

Una etiqueta `servidor-v<versión>` corre los tests y, si pasan, publica `ghcr.io/wansoft-tech/mcp-cliente:<versión>`. También se puede publicar a mano desde Actions («Run workflow»): toma la versión de `servidor/pyproject.toml`.

```bash
git tag servidor-v0.1.0 && git push origin servidor-v0.1.0
```

## Intermedio

Un solo servicio en Easypanel, en el proyecto `clientes-mcp`, con dominio público `provisioner.mcp.wansoft.tech`. Lo llama el Odoo de Wansoft y **solo responde a pedidos firmados**. Es el único que tiene el token de Easypanel.

| Ruta | Hace |
|---|---|
| `POST /connections` | Crea o actualiza el servidor de una persona del cliente (`c-<id>`), con su nivel (`lectura` por defecto, `escritura` o `metodos`). Espera hasta 20 segundos a que responda |
| `POST /connections/{id}/nivel` | Cambia el nivel sin pedir de nuevo la clave de API: lee las variables del servicio, reemplaza `MCP_NIVEL` y redespliega |
| `GET /connections/{id}` | Si el servicio existe y responde |
| `DELETE /connections/{id}` | Elimina el servicio, con su dominio. Repetirlo no falla |
| `POST /equipo`, `GET` y `DELETE /equipo/{id}` | Lo mismo para el servidor del equipo de Wansoft sobre una base del cliente (`ce-<id>`): perfil `equipo`, acceso completo |
| `POST /equipo/{id}/reiniciar` | Vuelve a desplegar sin tocar las variables, para que detecte la base de nuevo (staging cambia de nombre cada vez que Odoo.sh arma una copia) |
| `GET /health` | `{"status": "ok"}`, sin firma |

**Firma.** Cabeceras `X-Wansoft-Origen` (la dirección del Odoo que llama), `X-Wansoft-Fecha` (segundos Unix) y `X-Wansoft-Firma`: HMAC-SHA256 en hexadecimal de `<fecha>.<cuerpo>`, con el secreto de ese origen. Se rechazan las de más de 5 minutos.

**Un secreto y un prefijo por origen.** Producción crea `c-<id>` y staging `s-<id>`, cada uno con la API de Wansoft de su origen. Staging es una copia de producción: si compartieran secreto, una prueba en staging podría pisar el servidor de un cliente real.

### Variables de entorno

| Variable | Valor |
|---|---|
| `EASYPANEL_URL` | Dirección del panel vista desde el contenedor (`http://easypanel:3000` o la de Tailscale) |
| `EASYPANEL_TOKEN` | La clave de API del usuario de Easypanel. **Solo existe acá** |
| `MCP_IMAGE` | `ghcr.io/wansoft-tech/mcp-cliente:<versión>` |
| `MCP_DOMAIN` | `mcp.wansoft.tech` |
| `MCP_PROJECT` | `clientes-mcp` (por defecto) |
| `ORIGENES` | Una línea por Odoo: `<url> <prefijo> <secreto>`, por ejemplo `https://gnbsas.odoo.com c <secreto>`. Secretos de 32 caracteres o más |

Nunca registra cuerpos ni variables: llevan la clave de API del cliente.

## Puerta

`puerta/`: la entrada única del conector «Wansoft» (diseño §9 ter en
`wansoft_addons/docs/mcp-soporte-clientes.md`). Un solo conector para todos los
clientes: la persona entra con su usuario del portal de Wansoft y la puerta
reenvía cada pedido a su servidor. Servidor de autorización OAuth 2.1 (PKCE,
registro dinámico) sobre el SDK de MCP. No guarda códigos ni credenciales: los
firma. Credencial de 1 hora; la renovación le pregunta a Odoo si la conexión
sigue activa y da un plazo nuevo de 90 días. Imagen
`ghcr.io/wansoft-tech/mcp-puerta:<versión>`.

| Variable | Qué es |
|---|---|
| `PUERTA_URL` | Su dirección pública, sin barra final: `https://clientes.mcp.wansoft.tech` |
| `PUERTA_SECRETO` | Al menos 32 caracteres al azar. Firma lo que emite la puerta. Solo lo tiene la puerta |
| `ODOO_URL` | El Odoo de Wansoft: `https://gnbsas.odoo.com` (o el de staging, para la puerta de staging) |
| `PUERTA_ODOO_SECRETO` | Al menos 32 caracteres, **distinto** del anterior. El mismo valor va en el parámetro `wansoft_claude_connect.puerta_secret` de ese Odoo. Firma lo que se dicen Odoo y la puerta, y de él se deriva la clave del servidor de cada persona |
| `PUERTA_DESTINO` | Opcional. Cómo llegar al servidor de la persona. Por defecto `https://{host}`, su dominio público |
| `PUERTA_CLIENTES` | Archivo de clientes registrados (claude.ai). `/data/clientes.json` por defecto: montá un volumen en `/data` |

El servidor de cada persona y el intermedio no cambian: Odoo calcula la clave
del enlace a partir de `PUERTA_ODOO_SECRETO` y la puerta la vuelve a calcular
para reenviar. Nadie la ve ni la guarda.

### Claves de API cifradas (intermedio 0.2.8)

Odoo guarda cifrada la clave de API de cada base del equipo, así «Crear o
actualizar servidor» no la vuelve a pedir. La cifra con la clave pública del
intermedio (`GET /clave-publica`). Lo cifrado lleva el origen y la línea: el
intermedio lo rechaza si lo manda otro Odoo (por ejemplo, la copia de staging) o
si es para otra línea.

**No hay que configurar nada.** La primera vez que Odoo pide la clave pública,
el intermedio genera su clave privada y la guarda él mismo en sus variables de
Easypanel (`CLAVE_PRIVADA_B64`, en el servicio `PROVISIONER_SERVICE`, por
defecto `provisioner`). Si se borra esa variable, las claves guardadas en Odoo
dejan de servir y hay que volver a cargarlas una vez.
