import { useState, useEffect } from 'react';
import './Turni.css';

export default function Turni() {
  // Dati finti (Mock) - Sostituisci questo con i dati dal server di Robert
  const [turni, setTurni] = useState([
    {
      id: 1,
      data: 'Lun 15/12',
      orario: '9:00 - 13:00',
      punto: 'Torino Centro',
      volontari: ['Mario Rossi', 'Luca Bianchi', 'Cosimo Fini'],
      necessitaRinforzo: false,
      termometro: 'Alto' 
    },
    {
      id: 2,
      data: 'Lun 15/12',
      orario: '14:00 - 18:00',
      punto: 'Moncalieri',
      volontari: ['Anna Verdi'],
      necessitaRinforzo: true,
      termometro: 'Basso'
    },
    {
      id: 3,
      data: 'Mar 16/12',
      orario: '9:00 - 13:00',
      punto: 'Torino Barriera',
      volontari: ['Marco Neri', 'Giulia Gialli'],
      necessitaRinforzo: false,
      termometro: 'Medio'
    }
  ]);

  const getTermometroClass = (livello) => {
    if (livello === 'Alto') return 'termometro-alto';
    if (livello === 'Medio') return 'termometro-medio';
    return 'termometro-basso';
  };

  return (
    <div className="turni-container">
      <h2>Gestione Turni</h2>
      
      <div className="lista-turni">
        {turni.map((turno) => (
          <div key={turno.id} className="card-turno">
            {/* Intestazione del turno con data, orario e punto */}
            <div className="header-turno">
              <div>
                <strong>{turno.data}</strong> | {turno.orario}
                <span className="punto-ritiro">📍 {turno.punto}</span>
              </div>
              
              {/* Termometro per il punto */}
              <div className={`termometro ${getTermometroClass(turno.termometro)}`}>
                Copertura: {turno.termometro}
              </div>
            </div>

            {/* Lista dei volontari (senza rischio) */}
            <div className="dettagli-turno">
              <p><strong>Volontari assegnati:</strong> {turno.volontari.join(', ')}</p>
              
              {/* Badge "Da rinforzare" */}
              {turno.necessitaRinforzo && (
                <span className="badge-rinforzo">⚠️ Da rinforzare</span>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}