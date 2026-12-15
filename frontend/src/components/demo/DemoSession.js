import React, { useEffect, useState } from 'react';
import './DemoSession.css';

const MAX_SESSION_MS = 15 * 60 * 1000;
const MAX_HIDDEN_MS = 60 * 1000;

/**
 * Desmonta la app cuando nadie la usa: así se cierran el WebSocket y las consultas
 * periódicas, y una pestaña olvidada no mantiene encendido el servidor de la demo.
 */
const DemoSession = ({ children }) => {
  const [paused, setPaused] = useState(false);

  useEffect(() => {
    if (paused) return undefined;

    const pause = () => setPaused(true);
    const sessionTimer = setTimeout(pause, MAX_SESSION_MS);
    let hiddenTimer;

    const handleVisibility = () => {
      clearTimeout(hiddenTimer);
      if (document.visibilityState === 'hidden') {
        hiddenTimer = setTimeout(pause, MAX_HIDDEN_MS);
      }
    };
    document.addEventListener('visibilitychange', handleVisibility);

    return () => {
      clearTimeout(sessionTimer);
      clearTimeout(hiddenTimer);
      document.removeEventListener('visibilitychange', handleVisibility);
    };
  }, [paused]);

  if (paused) {
    return (
      <main className="demo-paused">
        <h1>Demo en pausa</h1>
        <p>La detuvimos porque llevaba un rato abierta. Los datos pueden haber vuelto al inicio.</p>
        <button type="button" onClick={() => setPaused(false)}>Continuar</button>
      </main>
    );
  }

  return (
    <>
      <p className="demo-banner">
        Demo pública con collares simulados. No ingreses datos reales: otros visitantes pueden verlos.
      </p>
      {children}
    </>
  );
};

export default DemoSession;
