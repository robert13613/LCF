# file: models.py (o all'interno del tuo main)
from sqlalchemy import Column, Integer, String, Boolean
from collegamentoDB import db  # Importa l'istanza creata dal tuo compagno

class UtenteDB(db.Base):
    __tablename__ = "utente"
    
    # Fondamentale per far puntare la query allo schema corretto su Supabase
    __table_args__ = {"schema": "riservato"}

    id = Column(Integer, primary_key=True)
    email = Column(String, unique=True, nullable=False)
    password_hash = Column(String, nullable=False)
    ruolo = Column(String, nullable=False)
    soggetto_id = Column(String)
    attivo = Column(Boolean, default=True)