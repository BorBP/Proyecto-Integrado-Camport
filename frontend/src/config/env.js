/** Permite una ruta relativa cuando la página y la API comparten dominio. */
export const resolveWsUrl = (value, location = window.location) => {
  if (!value.startsWith('/')) return value;
  const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${protocol}//${location.host}${value}`;
};

export const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api';
export const WS_URL = resolveWsUrl(import.meta.env.VITE_WS_URL || 'ws://localhost:8000/ws/telemetria/');
export const DEMO_MODE = import.meta.env.VITE_DEMO_MODE === 'true';
