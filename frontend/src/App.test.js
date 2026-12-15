import { render, screen } from '@testing-library/react';
import App from './App';

describe('App routing sin sesión', () => {
  beforeEach(() => {
    localStorage.clear();
  });

  test('muestra pantalla de inicio de sesión a visitante no autenticado', () => {
    render(<App />);
    expect(screen.getByRole('button', { name: /iniciar sesión/i })).toBeInTheDocument();
    expect(screen.getByPlaceholderText(/ingrese su usuario/i)).toBeInTheDocument();
    expect(screen.getByPlaceholderText(/ingrese su contraseña/i)).toBeInTheDocument();
  });
});
