import React from 'react'
import ReactDOM from 'react-dom/client'
import { RouterProvider, createBrowserRouter } from 'react-router-dom'
import App from './App.jsx'
import './index.css'

// Importiamo le pagine che hai appena creato
import Scadenze from './pages/Scadenze.jsx'
import Turni from './pages/Turni.jsx'
import Impatto from './pages/Impatto.jsx'
import Messaggi from './pages/Messaggi.jsx'
import Moduli from './pages/Moduli.jsx'

// Creiamo il router
const router = createBrowserRouter([
  {
    path: "/",
    element: <App />, // App farà da "contenitore" con il menu
    children: [
      { index: true, element: <Scadenze /> }, // La pagina iniziale
      { path: "turni", element: <Turni /> },
      { path: "impatto", element: <Impatto /> },
      { path: "messaggi", element: <Messaggi /> },
      { path: "moduli", element: <Moduli /> },
    ],
  },
])

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <RouterProvider router={router} />
  </React.StrictMode>,
)