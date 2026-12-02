# CarSense frontend

TypeScript + Vite, no UI framework. Three parts:

- `src/questions.ts`: the question screen, reference clip buttons, and recording or uploading the noise
- `src/results.ts`: diagnoses, Stop driving / See a mechanic warnings, part image and video, cost, explanation
- `src/api.ts`, `src/types.ts`: calls to the Flask API in `backend/app.py` (see `docs/http-api.md`)

## Run it

Start the backend first (from `backend/` with the venv active):

```
python app.py
```

Then, from `frontend/`:

```
npm install
npm run dev
```

Open http://localhost:5173. The dev server forwards `/api` and `/media` to Flask on port 5000; set `CARSENSE_API` to use another address.

## Build

```
npm run build
```

Type-checks with `tsc` and writes the production files to `dist/`. `npm run preview` serves the build with the same proxy.

Recording uses the browser's `MediaRecorder`, which needs `localhost` or HTTPS. If the microphone is not available the user can still upload a file.
