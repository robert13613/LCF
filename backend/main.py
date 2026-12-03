<<<<<<< Updated upstream
import os
import uvicorn
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from server.server_web import api as server_web_router, ApiError
from WRDati.scrittura_dati import router as wr_dati_router

# Quando trasformerai il login in un APIRouter, ti basterà decommentare questa riga:
# from login.login import router as login_router

app = FastAPI(title="Buby Solidale – API", version="0.2.0-bozza")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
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
app.include_router(server_web_router)
app.include_router(wr_dati_router)
# app.include_router(login_router)

if __name__ == "__main__":
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", 8000))
    uvicorn.run("main:app", host=host, port=port, reload=True)
=======
from login import auntenticazione 

>>>>>>> Stashed changes
