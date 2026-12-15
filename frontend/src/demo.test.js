import React from 'react';
import { act, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { vi } from 'vitest';

import LoginForm from './components/auth/LoginForm';
import DemoSession from './components/demo/DemoSession';
import { resolveWsUrl } from './config/env';

const demoLogin = vi.hoisted(() => vi.fn());

vi.mock('./config/env', async (importOriginal) => ({
  ...(await importOriginal()),
  DEMO_MODE: true,
}));

vi.mock('./context/AuthContext', () => ({
  useAuth: () => ({ login: vi.fn(), demoLogin }),
}));

const setVisibility = (state) => {
  Object.defineProperty(document, 'visibilityState', { configurable: true, value: state });
  fireEvent(document, new Event('visibilitychange'));
};

describe('Demo pública', () => {
  beforeEach(() => {
    demoLogin.mockReset().mockResolvedValue({ success: true });
  });

  afterEach(() => {
    setVisibility('visible');
    vi.useRealTimers();
  });

  test('entra con un clic según el rol elegido', async () => {
    render(<LoginForm />, { wrapper: MemoryRouter });
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /entrar como trabajador/i }));
    });
    expect(demoLogin).toHaveBeenCalledWith('trabajador');
  });

  test('muestra un mensaje cuando la demo no responde', async () => {
    demoLogin.mockResolvedValue({ success: false, error: 'Error al iniciar sesión' });
    render(<LoginForm />, { wrapper: MemoryRouter });
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /entrar como administrador/i }));
    });
    expect(screen.getByRole('alert')).toHaveTextContent(/intenta de nuevo/i);
  });

  test('se pausa al cumplir el tiempo y vuelve al continuar', () => {
    vi.useFakeTimers();
    render(<DemoSession><p>panel en vivo</p></DemoSession>);
    act(() => vi.advanceTimersByTime(15 * 60 * 1000));
    expect(screen.queryByText('panel en vivo')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /continuar/i }));
    expect(screen.getByText('panel en vivo')).toBeInTheDocument();
  });

  test('se pausa si la pestaña queda oculta, pero no por un cambio breve', () => {
    vi.useFakeTimers();
    render(<DemoSession><p>panel en vivo</p></DemoSession>);
    setVisibility('hidden');
    act(() => vi.advanceTimersByTime(30 * 1000));
    setVisibility('visible');
    act(() => vi.advanceTimersByTime(60 * 1000));
    expect(screen.getByText('panel en vivo')).toBeInTheDocument();
    setVisibility('hidden');
    act(() => vi.advanceTimersByTime(60 * 1000));
    expect(screen.queryByText('panel en vivo')).not.toBeInTheDocument();
  });

  test('arma la URL del WebSocket con el dominio actual', () => {
    const https = { protocol: 'https:', host: 'demo.example' };
    expect(resolveWsUrl('/ws/telemetria/', https)).toBe('wss://demo.example/ws/telemetria/');
    expect(resolveWsUrl('ws://localhost:8000/ws/', https)).toBe('ws://localhost:8000/ws/');
  });
});
