# AI Fitness Coach

BSCS 5F, Artificial Intelligence, The University of Lahore (instructor: Mam Saba Ramzan)

Group: Fatima Sarwar 70173356, Alishba Amjad 70175452, Tuba Sajid 70175356, Ramla Qasim 70175483

The app watches a workout (uploaded video or live webcam), finds the exercise, counts the reps, checks the
form and coaches the user. Exercises: squat, push-up, biceps curl.

## Folders

```
Project_AI/
├── frontend/        React + Vite page (everything the user sees)
│   └── src/  pages/ (Upload, Live, Progress, Profile)  components/  lib/  App.jsx  styles.css
├── backend/         FastAPI server
│   ├── server.py    routes: video upload, live websocket, chat, profile, history
│   ├── database.py  SQLite: workouts, profiles, PIN login, goals, streak
│   └── coach.py     coach message, suggestions, trainer chat, Groq client, voice
├── ai/              the AI only
│   ├── pose.py          MediaPipe BlazePose: 33 body points
│   ├── geometry.py      joint angles
│   ├── features.py      landmarks -> features for the model
│   ├── classifier.py    BiLSTM that recognises the exercise
│   ├── rep_counter.py   reps, half reps, form problems
│   ├── analyzer.py      frame by frame: pose -> reps -> form, photos, report
│   ├── video.py         analyse a whole video file
│   ├── models/          exercise_bilstm.npz, pose_landmarker_lite.task
│   └── training/        extract.py, bilstm.py, Colab notebook, results (metrics, graphs)
├── streamlit_app/   the first version of the page, kept on its own (Streamlit)
├── data/            fitness.db (saved workouts, created automatically)
└── tests/           test_*.py
```

## Run (Windows PowerShell, from this folder)

React page + server, then open http://127.0.0.1:8000

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.server:app --host 127.0.0.1 --port 8000
```

The page is already built in `frontend/dist`. After changing the frontend:

```powershell
cd frontend
npm install        # first time only
npm run build
```

Streamlit version (separate, optional):

```powershell
.\.venv\Scripts\python.exe -m streamlit run streamlit_app/app.py
```

## AI coach messages (optional)

Copy `.env.example` to `.env` and put your key after `LLM_API_KEY=` (Groq: console.groq.com).
Without a key the app still works and uses built-in rule based answers. Never commit `.env`.

## Tests

```powershell
foreach ($t in Get-ChildItem tests\test_*.py) { .\.venv\Scripts\python.exe $t.FullName }
```

## Note

The app gives general fitness feedback only. It is not medical advice.
