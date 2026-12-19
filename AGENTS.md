# AI Stems Studio: convenciones del repo

App web local que separa canciones en stems con Demucs sobre una GPU NVIDIA: FastAPI (`backend/`), React + Vite (`frontend/`) y un agente opcional para ARO Music (`backend/app/agent.py`).

## Límites

- La app tiene que seguir funcionando sola, sin ARO Music ni `.env`.
- No leer ni escribir `.env` ni secretos. Las variables nuevas se documentan en `.env.example`.
- No parar ni recrear el contenedor del usuario (`ai-stems-local-studio`) sin su permiso: para probar, otra etiqueta de imagen y otro nombre.

## Código

- Cambios mínimos y con el estilo del archivo. Python 3.10 (el de la imagen). Finales de línea LF.
- Un trabajo de GPU a la vez.
- El protocolo del agente lo define ARO Music (`backend/app/routers/stems.py` de ese repo): si cambia uno, cambia el otro.

## Tests

- Backend: `python -m pytest backend/tests`. No necesitan GPU ni Demucs; los del agente usan `ffmpeg`.
- Frontend: `npm ci`, `npm test` y `npm run build` en `frontend/`.
- Todo arreglo lleva un test que falle sin él.
