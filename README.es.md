[🇷🇺 Русский](README.md) · [🇬🇧 English](README.en.md) · [🇨🇳 中文](README.zh.md) · 🇪🇸 Español

![FrameProof: en un screencast de 38:32, claude-video en su modo por defecto pasa 20:51 sin ningún fotograma; FrameProof, como máximo 0:14](docs/og.en.png)

# FrameProof

**FrameProof permite que un agente de IA vea un vídeo. Por defecto, el agente recibe un fotograma al menos cada 15 segundos, y puedes comprobar con un solo comando cada fotograma que cite en su respuesta.**

[![PyPI](https://img.shields.io/pypi/v/frameproof?color=1f6feb)](https://pypi.org/project/frameproof/)
[![tests](https://github.com/edvardgrishin27/frameproof/actions/workflows/ci.yml/badge.svg)](https://github.com/edvardgrishin27/frameproof/actions/workflows/ci.yml)
[![python](https://img.shields.io/badge/python-3.10%2B-3776ab)](#instalación)
[![API keys](https://img.shields.io/badge/API%20keys-none-555555)](#límites)
[![license](https://img.shields.io/badge/license-MIT-97ca00)](LICENSE)

YouTube · Loom · Kinescope · grabación de Zoom · mp4 local · Claude Code · Codex · Antigravity · DeepSeek Harness

## Pruébalo

```bash
pip install "frameproof[net,mcp]"
frameproof install --for auto
```

`--for auto` instala la skill, el agente revisor y el servidor MCP en cada entorno de agentes
que encuentra: Claude Code, Codex, Antigravity, DeepSeek Harness. Reinicia el entorno y pídele
al agente algo normal:

> mira https://youtube.com/watch?v=... y dime qué comando escribe en el minuto 4:12

Necesitas Python 3.10 o posterior y `ffmpeg`. Para revisar tu sistema: `frameproof doctor`.

> **Para principiantes.** Un agente no puede ver un vídeo por sí solo. Normalmente recibe unas
> pocas decenas de fotogramas. En una grabación de pantalla, eso hace que se pierda partes
> largas del vídeo, y después describe cosas que no vio. FrameProof le da al agente
> fotogramas sin huecos largos y lo obliga a citar un fotograma concreto. Abres la cita y ves
> si el agente tiene razón.

![Cinco pasos en una terminal: informe de cobertura, búsqueda, fotogramas, respuesta del agente, comprobación](docs/demo.en.gif)

<sub>Salida real de FrameProof en un vídeo de 8:51. La respuesta del agente es un ejemplo: tiene 2 citas rotas y 1 fotograma que el agente no abrió.</sub>

## Qué obtienes

- **El agente no se pierde partes largas del vídeo.** FrameProof toma un fotograma cuando la
  pantalla cambia claramente, y además al menos uno cada 15 segundos. Si no hay fotograma
  disponible, el informe muestra el hueco: `NO FRAME  25:30 – 25:59   (29 s)`.
- **Puedes comprobar la respuesta.** Cada afirmación sobre la pantalla lleva una etiqueta, por
  ejemplo `[12:30 / f0097]`. El comando `frameproof verify` detecta un fotograma inventado o una
  marca de tiempo incorrecta, sin llamar a ningún modelo.
- **El vídeo se queda en tu ordenador.** FrameProof funciona en local y no necesita claves de API.
- **El agente no gasta tu límite.** Primero busca en el audio y en el texto de la pantalla, sin
  imágenes, y solo abre el fotograma del momento que necesita. Un fotograma cuesta unos
  1200 tokens.
- **Cursos de Kinescope.** yt-dlp no tiene descargador para Kinescope; FrameProof descarga
  estos cursos por su cuenta.

## Para quién es

- Aprendes con vídeos y cursos, y necesitas comandos y marcas de tiempo exactos.
- Tomas notas de una llamada grabada y no puedes subir la grabación a un servicio en la nube.
- Escribes una reseña de un vídeo y citas momentos concretos.
- Analizas la grabación de pantalla de un error, enviada por un cliente.

**Cuándo no necesitas FrameProof:** el vídeo es corto y tu pregunta trata solo de lo que se dice. En
ese caso basta con una transcripción o con claude-video.

## Por qué lo necesitas

Por defecto, claude-video elige fotogramas cuando cambia la escena. En una grabación de
pantalla la escena apenas cambia: una línea nueva en la terminal es demasiado pequeña para un
detector de escenas. En un screencast de 38 minutos, claude-video pasó 20 minutos y 51 segundos
seguidos sin ningún fotograma. claude-real-video añade fotogramas entre cambios de escena, pero
también tiene huecos de hasta 2 minutos y 23 segundos.

Probamos tres herramientas en tres vídeos el 5 de diciembre de 2026. Un hueco significa que en
ese tiempo no se tomó ningún fotograma. Si la pantalla no cambió, el agente no perdió nada; si
cambió, el agente no ve ese cambio. La prueba no indica cuál de los dos casos ocurrió.

![Cobertura de fotogramas en tres vídeos: FrameProof, claude-video y claude-real-video](docs/coverage.en.png)

| Vídeo | claude-video 0.3.2 | claude-real-video 0.10.8 | FrameProof 0.8.0 |
|---|---|---|---|
| Guía en screencast, 38:32 | 19 fotogramas, hasta **20:51** sin fotograma | 311 fotogramas, hasta 2:23 | 231 fotogramas, hasta **0:14** |
| Charla con diapositivas, 59:47 | 19 fotogramas, hasta **8:54** | 600 fotogramas, hasta 0:46 | 287 fotogramas, hasta **0:14** |
| Vídeo editado, 8:51 | 100 fotogramas, hasta 2:28 | 422 fotogramas, hasta **0:09** | 53 fotogramas, hasta 0:14 |
| Tiempo de proceso del screencast de 38:32 | 50 s | 318 s | 46 s |

Las tres herramientas se ejecutaron en su modo por defecto, con el mismo archivo, en un Apple M5 Pro. En el
vídeo editado, claude-real-video tiene un hueco más corto que FrameProof, pero usa 8 veces más
fotogramas. Con la opción `--text-anchors`, que su README recomienda para grabaciones de
pantalla, su hueco en el screencast baja a 1:39.
En claude-video puedes activar a mano el modo `efficient` con un `--max-frames` grande y
`--no-dedup`. En los tres vídeos eso da huecos más cortos que FrameProof, pero tienes que conocer
esos tres ajustes, y en la charla produjo 107.523 fotogramas.

Medimos la versión 0.8.0; la selección de fotogramas es la misma en la 0.9.2.
La prueba completa, las versiones y los comandos para repetirla están en
[bench/RESULTS.md](bench/RESULTS.md) (en ruso).

## Dónde funciona

| Entorno | Qué añade `frameproof install` | Prueba real del 2026-12-05 |
|---|---|---|
| Claude Code 2.1 | skill, agente revisor, MCP | MCP: los fotogramas llegan como imágenes, la respuesta pasó `verify` |
| Codex 0.153 | skill, agente revisor, MCP | MCP: índice, búsqueda, fotogramas como imágenes, `verify`; el revisor se ejecutó como subagente, abrió él mismo los fotogramas y refutó una afirmación falsa |
| Antigravity 2.37 | skill, agente revisor, MCP | en la CLI 1.5 (`agy -p`) mediante MCP: índice, búsqueda, fotogramas, `verify`; el revisor refutó una afirmación falsa a partir del fotograma |
| DeepSeek Harness 0.3 | skill (compartida con Codex), MCP | en la aplicación con el modelo V4.1 Flash: índice, fotogramas como imágenes, `verify`; V4 Pro no ve imágenes, así que responde con la voz y el texto de la pantalla |

El servidor MCP sirve para entornos donde el agente no puede abrir un archivo de imagen por sí
mismo: la herramienta `frameproof_frames` devuelve el fotograma dentro del resultado. Para
iniciarlo a mano: `frameproof mcp`.

En la CLI de Antigravity sin interfaz (`agy -p`) hay que permitir las llamadas MCP en el ajuste
`permissions.allow`, por ejemplo `mcp(frameproof/frameproof_frames)`. La aplicación pide el
permiso por sí sola.

## Cómo funciona

![Cómo funciona FrameProof: vídeo, índice, búsqueda, fotograma, comprobación](docs/how.en.png)

1. **Índice.** `frameproof index` toma los fotogramas y obtiene los subtítulos o hace una
   transcripción local. También puede leer el texto de la pantalla (OCR). No envía imágenes al agente.
2. **Búsqueda.** `frameproof search` encuentra palabras en el audio y en el texto de la pantalla,
   con sus marcas de tiempo.
3. **Fotograma.** `frameproof frames --at 4:12` devuelve la imagen solo de ese momento.
4. **Comprobación.** `frameproof verify` compara cada etiqueta de la respuesta con el índice.

## En qué se diferencia

Comparación a fecha de 2026-12-05. 🔬 significa «lo medimos nosotros». Un enlace [doc] lleva al
README del autor en el commit que revisamos.

| | FrameProof 0.9.2 | claude-video 0.3.2 | claude-real-video 0.10.8 |
|---|---|---|---|
| Cómo elige los fotogramas por defecto | en cada cambio claro de la pantalla, y al menos cada 15 s | en los cambios de escena, hasta 100 fotogramas [doc](https://github.com/bradautomates/claude-video/blob/03ceb42/README.md#detail-and-focus) | en los cambios de escena, sin duplicados [doc](https://github.com/HUANGCHIHHUNGLeo/claude-real-video/blob/25f4bd0/README.md) |
| Tramo más largo sin fotograma, screencast de 38:32 | 🔬 0:14 | 🔬 20:51 | 🔬 2:23 |
| Comprueba las citas de fotogramas en la respuesta | sí, `verify`, 11 códigos | no | no |
| Texto de la pantalla (OCR) | sí: integrado en macOS y Windows, tesseract en Linux | no, la documentación sugiere subir la resolución [doc](https://github.com/bradautomates/claude-video/blob/03ceb42/README.md) | no en la versión gratuita, sí en la de pago [doc](https://github.com/HUANGCHIHHUNGLeo/claude-real-video/blob/25f4bd0/README.md) |
| El vídeo se queda en tu ordenador | siempre | en modo `local`; con una clave de Gemini, el vídeo va a Google [doc](https://github.com/bradautomates/claude-video/blob/03ceb42/README.md#choose-an-engine) | sí [doc](https://github.com/HUANGCHIHHUNGLeo/claude-real-video/blob/25f4bd0/README.md) |
| Servidor MCP | sí, `frameproof mcp` | no | sí [doc](https://github.com/HUANGCHIHHUNGLeo/claude-real-video/blob/25f4bd0/README.md#mcp-server-claude-desktop--cursor--any-mcp-client) |
| Búsqueda en todos los vídeos vistos | no | no | sí, `crv-ask` [doc](https://github.com/HUANGCHIHHUNGLeo/claude-real-video/blob/25f4bd0/README.md#memory--ask-across-everything-youve-watched) |
| Codex | skill, agente revisor y MCP | plugin de Codex [doc](https://github.com/bradautomates/claude-video/blob/03ceb42/README.md#codex) | skill mediante `npx skills` [doc](https://github.com/HUANGCHIHHUNGLeo/claude-real-video/blob/25f4bd0/README.md) |
| Kinescope | sí, con su propio descargador | mediante yt-dlp, que a 2026-12-05 no tiene descargador de Kinescope | mediante yt-dlp, que a 2026-12-05 no tiene descargador de Kinescope |

En qué son mejores otras herramientas: claude-real-video puede buscar en todos los vídeos vistos;
FrameProof busca en un solo índice cada vez. Los modelos en la nube como Gemini ven el vídeo completo,
pero tienes que subir el vídeo y usar una clave de API.

## Comprobar una respuesta

![frameproof verify en un vídeo de 8:51: tres etiquetas coinciden, una tiene una marca de tiempo incorrecta, un fotograma no está en el índice, un fotograma no lo abrió el agente](docs/verify.en.png)

```bash
frameproof verify answer.md --out ~/.frameproof/<carpeta del índice>
```

`verify` da 11 códigos y no llama a ningún modelo. Seis son fallos, es decir, citas rotas: por
ejemplo, el fotograma no existe, la marca de tiempo es incorrecta o el momento cae en un hueco. Cinco son
dudas: por ejemplo, el texto citado no aparece en la pantalla o el comando `frames` nunca entregó ese
fotograma. `verify` no comprueba el significado de un fotograma. Para eso hay un segundo nivel:
un agente revisor aparte ve solo el fotograma y la afirmación, e intenta demostrar que la
afirmación es falsa. Solo se pone en marcha cuando lo pides.

## Instalación

```bash
pip install "frameproof[net,mcp]"   # net: yt-dlp para enlaces; mcp: el servidor MCP
frameproof doctor                   # muestra tu sistema y los entornos de agentes encontrados
frameproof install --for auto       # todos los entornos encontrados; o --for codex,antigravity
```

Después de `pip install -U`, vuelve a ejecutar `frameproof install --for auto --force`: Codex,
Antigravity y DeepSeek Harness usan una copia de la skill.

- **ffmpeg** es obligatorio: `brew install ffmpeg` en macOS, `sudo apt install ffmpeg` en
  Debian y Ubuntu.
- **YouTube** necesita un runtime de JavaScript: `deno`, `node`, `bun` o `quickjs`. Para
  comprobarlo, ejecuta `frameproof doctor` y mira la línea JS.
- **El texto de la pantalla** (`--ocr`) funciona sin instalar nada en macOS (Apple Vision) y
  Windows (Windows.Media.Ocr). Para el español en macOS, define
  `FRAMEPROOF_OCR_LANG=es-ES,en-US`. En Linux, instala tesseract: `sudo apt install
  tesseract-ocr tesseract-ocr-spa` y define `FRAMEPROOF_OCR_LANG=spa+eng`. Para ver qué motor
  encontró FrameProof, ejecuta `frameproof doctor`.

Otros agentes que leen el formato de skill (Cursor, Copilot):
`npx skills add edvardgrishin27/frameproof -g`. No los hemos probado en un entorno real.

## Comandos

| Comando | Qué hace |
|---|---|
| `index` | crea el índice del vídeo y muestra el informe de cobertura |
| `search` | busca palabras en el audio y en el texto de la pantalla, sin imágenes |
| `frames` | devuelve el fotograma de un momento, o una hoja de miniaturas |
| `caption` | guarda la nota del agente sobre un fotograma |
| `report` | muestra la cobertura de un índice |
| `verify` | compara las etiquetas de una respuesta con el índice |
| `doctor` | revisa tu sistema |
| `install` | añade la skill, el agente revisor y MCP a los entornos de agentes |
| `mcp` | inicia el servidor MCP para los entornos de agentes |

## Límites

- FrameProof puede perderse un cambio que empieza y termina entre dos fotogramas, es decir, en
  menos de 15 segundos.
- FrameProof no comprueba el significado. `verify` comprueba la cita del fotograma, no lo que el
  agente entendió de él.
- FrameProof no envía el vídeo a la red. Pero el modelo del agente ve los fotogramas que el
  agente abre.
- El modo por defecto no es rápido. En un vídeo de 38 minutos, elegir y extraer los fotogramas
  llevó 46 segundos, sin contar la descarga, la transcripción ni el OCR. La opción `--fast` lo
  reduce a segundos, pero obtienes menos fotogramas.
- La salida del programa está en inglés o en ruso, según el idioma del sistema. Para usar el
  inglés: `--ui-lang en` o `FRAMEPROOF_LANG=en`. La skill y el agente revisor también existen
  solo en inglés y en ruso.
- La referencia completa solo existe en inglés y en ruso.

## Más información

- [Referencia completa](docs/reference.en.md) (en inglés): opciones, todos los códigos de
  `verify`, Kinescope, Windows y Linux.
- [Qué prometemos y cómo comprobarlo](CLAIMS.md) (en ruso).
- [Comparativa con otras herramientas](bench/RESULTS.md) (en ruso).

## Licencia

[MIT](LICENSE). Autor: Edvard Grishin.
