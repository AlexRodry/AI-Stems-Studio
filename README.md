# AI Stems Studio

AI Stems Studio es una aplicacion web local para separar canciones en stems usando Demucs sobre GPU NVIDIA dentro de Docker.

La app esta pensada para ejecutarse en tu propio ordenador, con una interfaz moderna para:

- subir canciones por drag and drop
- elegir entre varios modelos Demucs
- separar en stems con aceleracion CUDA
- escuchar todos los stems sincronizados
- hacer seek sobre la waveform completa
- usar `mute` y `solo`
- descargar cada stem o un ZIP con todos

## Demo local

La aplicacion se sirve en:

- [http://localhost:7860](http://localhost:7860)

## Caracteristicas

- Interfaz web local con React + TypeScript + Vite
- Backend FastAPI para jobs, artefactos y descargas
- Separacion con Demucs sobre NVIDIA CUDA
- Entrada soportada: `.m4a`, `.flac`, `.mp3`, `.aif`, `.aiff`, `.wav`
- Waveform maestro con seek por click
- Reproductor multistem sincronizado
- Descarga individual por stem
- Descarga global ZIP
- Cache persistente de modelos en Docker
- Persistencia del ultimo job en navegador para recuperar resultados tras recargar la pagina

## Modelos disponibles

La app expone estos modelos para seleccionarlos desde la UI:

| Modelo | Familia | Stems | Descripcion |
| --- | --- | ---: | --- |
| `htdemucs` | HTDemucs v4 | 4 | Balance recomendado entre velocidad y calidad |
| `htdemucs_ft` | HTDemucs v4 | 4 | Variante fine-tuned con mejor calidad global |
| `htdemucs_6s` | HTDemucs v4 | 6 | Anade `guitar` y `piano` |
| `hdemucs_mmi` | HDemucs v3 | 4 | Variante hibrida v3 entrenada con mas datos |
| `mdx` | Demucs + HDemucs | 4 | Ensemble tipo bag-of-models |
| `mdx_extra` | HDemucs | 4 | Ensemble entrenado con datos extra |
| `mdx_q` | Demucs + HDemucs | 4 | Variante cuantizada |
| `mdx_extra_q` | HDemucs | 4 | Variante cuantizada extra |

## Requisitos

- Windows con Docker Desktop
- Docker Desktop usando motor Linux / WSL2
- GPU NVIDIA compatible con Docker GPU
- Driver NVIDIA con soporte CUDA en host

## Arranque rapido

```bash
docker compose up --build -d
```

Despues abre:

- [http://localhost:7860](http://localhost:7860)

Para parar la app:

```bash
docker compose down
```

## Agente de ARO Music (opcional)

Con [ARO Music](https://github.com/AlexRodry/a.ro-music) en un servidor, este PC puede separar lo que se pida desde alli.
El agente abre la conexion, asi que el PC no expone ningun puerto y lo pedido espera mientras esta apagado.

1. Copia `.env.example` a `.env` y rellena `ARO_MUSIC_URL` y `ARO_MUSIC_AGENT_TOKEN`.
2. Arranca con el perfil `aro`:

```bash
docker compose --profile aro up --build -d
docker compose logs -f aro-agent
```

El agente usa la API local, sube los WAV mas un `instrumental.wav` (todo menos la voz) y borra aqui el trabajo.
Si la app local esta ocupada, espera a que termine.

## Como funciona

1. Subes una cancion desde la interfaz.
2. El backend la normaliza a WAV PCM 44.1 kHz stereo con `ffmpeg`.
3. Demucs separa el audio en GPU.
4. La app genera:
   - WAVs finales por stem
   - previews MP3 para escucha fluida en navegador
   - waveform maestro en JSON
   - ZIP global con todos los stems
5. El frontend sincroniza todos los stems para reproducirlos como mezcla o por separado.

## Estructura del proyecto

- `frontend/`: interfaz React/Vite
- `backend/`: API FastAPI, jobs, separacion y artefactos
- `Dockerfile`: build multi-stage con frontend + backend
- `docker-compose.yml`: servicio local con GPU y volumenes persistentes

## Desarrollo local

### Frontend

```bash
cd frontend
npm install
npm run build
```

### Backend

```bash
python -m venv backend/.venv
backend/.venv/Scripts/python -m pip install fastapi httpx python-multipart pytest
backend/.venv/Scripts/python -m pytest backend/tests
```

## Pruebas realizadas

- Tests backend de API basica
- Build de frontend
- Validacion de `docker compose config`
- Validacion end-to-end de separacion real dentro del contenedor

## Notas de GPU

- El contenedor usa PyTorch CUDA y Demucs sobre GPU NVIDIA.
- Si Docker Desktop no tiene el motor Linux levantado, la app no arrancara.
- Los pesos de los modelos se descargan la primera vez y se guardan en el volumen `model-cache`.
- La app ejecuta un job cada vez para dedicar la GPU a una sola separacion y evitar conflictos de VRAM.

## Troubleshooting

### La app arranca pero no separa

Comprueba:

- que Docker Desktop esta en modo Linux
- que `nvidia-smi` funciona en host
- que el contenedor ve la GPU

```bash
docker exec ai-stems-local-studio nvidia-smi
```

### Quiero reconstruir desde cero

```bash
docker compose down
docker compose up --build -d
```

### Quiero borrar resultados anteriores

La app guarda resultados dentro del volumen `jobs-data`. Si quieres resetear datos y cache:

```bash
docker compose down -v
```

## Fuentes y creditos

Este proyecto no implementa un modelo propio. AI Stems Studio es una interfaz local y dockerizada construida encima de Demucs.

Referencias principales:

- Repositorio oficial de Demucs de Facebook Research / Meta:
  [facebookresearch/demucs](https://github.com/facebookresearch/demucs)
- En ese repositorio se indica que fue archivado el **1 de enero de 2025** y que el autor redirige al fork:
  [adefossez/demucs](https://github.com/adefossez/demucs)
- README oficial de Demucs con descripcion de modelos `htdemucs`, `htdemucs_ft`, `htdemucs_6s`, `hdemucs_mmi` y familia MDX:
  [README oficial](https://github.com/facebookresearch/demucs)
- Paquete Python usado por esta app:
  [demucs en PyPI](https://pypi.org/project/demucs/)

Modelos y pesos:

- Los modelos se obtienen a traves del paquete `demucs` y de los checkpoints publicos asociados por el propio proyecto Demucs.
- AI Stems Studio solo ofrece una capa de uso local, UI y orquestacion Docker sobre esos modelos publicos.

## Licencia

Este repositorio se distribuye bajo licencia MIT. Revisa tambien las licencias y terminos del proyecto Demucs y de sus modelos originales antes de redistribuir pesos, derivados o servicios comerciales basados en ellos.
