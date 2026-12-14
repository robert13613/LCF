import os
import uvicorn
from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from server.server_web import api as server_web_router, ApiError
from server.area_utenti import api as area_utenti_router
from login.autenticazione import get_current_user
from login.login import router as login_router

app = FastAPI(title="Buby Solidale – API", version="0.2.3")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_origin_regex=r"https://.*\.azurecontainerapps\.io",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(ApiError)
async def api_error_handler(request: Request, exc: ApiError):
    return JSONResponse(
        status_code=exc.status_code,
        content={"errore": {"codice": exc.codice, "messaggio": exc.messaggio}},
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    errors = exc.errors()
    is_body = any(err["loc"][0] == "body" for err in errors if err.get("loc"))
    dettagli = "; ".join([f"{err['loc'][-1]}: {err['msg']}" for err in errors])
    if is_body:
        return JSONResponse(
            status_code=422,
            content={"errore": {"codice": "dati_non_validi", "messaggio": dettagli}},
        )
    return JSONResponse(
        status_code=400,
        content={"errore": {"codice": "parametro_non_valido", "messaggio": dettagli}},
    )


# Collega tutti i moduli dell'applicazione
@app.get("/")
def root():
    return {"servizio": "Buby Solidale API"}


@app.get("/health")
def health():
    return {"stato": "ok"}


app.include_router(login_router)
app.include_router(server_web_router, dependencies=[Depends(get_current_user)])
# Area volontario, rinforzi e donazioni: ogni endpoint controlla da sé token e ruolo
app.include_router(area_utenti_router, dependencies=[Depends(get_current_user)])

if __name__ == "__main__":
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", 8000))
    uvicorn.run("main:app", host=host, port=port, reload=True)
