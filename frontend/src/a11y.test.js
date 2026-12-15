import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { vi } from 'vitest';

import LoginForm from './components/auth/LoginForm';
import UserDashboard from './components/dashboard/UserDashboard';
import AlertasManager from './components/dashboard/AlertasManager';
import NotificationBell from './components/dashboard/NotificationBell';
import GeofenceEditor from './components/admin/GeofenceEditor';
import UserTable from './components/admin/UserTable';
import AnimalTable from './components/admin/AnimalTable';
import * as api from './services/api';

vi.mock('./context/AuthContext', () => ({
  useAuth: () => ({
    user: { username: 'admin_campo', is_staff: true },
    login: vi.fn().mockResolvedValue({ success: true }),
    logout: vi.fn(),
  }),
}));

vi.mock('./hooks/useWebSocket', () => ({
  default: () => ({
    lastMessage: null,
    isConnected: true,
  }),
}));

vi.mock('./components/map/MapContainer', () => ({
  default: ({ animales = [] }) => (
    <div data-testid="mock-map">Mapa ({animales.length})</div>
  ),
}));

vi.mock('react-leaflet', () => ({
  MapContainer: ({ children }) => <div data-testid="mock-leaflet">{children}</div>,
  TileLayer: () => null,
  Polygon: () => null,
  Marker: ({ children }) => <div>{children}</div>,
  Popup: ({ children }) => <div>{children}</div>,
  useMapEvents: () => null,
}));

describe('Accesibilidad e interacción semántica de CAMPORT', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  test('LoginForm asocia etiquetas reales a cada campo y usa controles accesibles', () => {
    render(
      <MemoryRouter>
        <LoginForm />
      </MemoryRouter>
    );

    const userInput = screen.getByLabelText(/usuario/i);
    const passInput = screen.getByLabelText(/contraseña/i);

    expect(userInput).toHaveAttribute('autocomplete', 'username');
    expect(passInput).toHaveAttribute('autocomplete', 'current-password');
    expect(screen.getByRole('button', { name: /iniciar sesión/i })).toHaveAttribute('type', 'submit');
  });

  test('UserDashboard usa botones semánticos para seleccionar animales y cerrar detalles', async () => {
    vi.spyOn(api.animalService, 'getAll').mockResolvedValue([
      {
        collar_id: 'COL-001',
        display_id: 'BOV-01',
        tipo_animal: 'BOVINO',
        raza: 'Angus',
        edad: 4,
        peso_kg: 480,
        sexo: 'M',
        color: 'Negro',
        geocerca_nombre: 'Potrero Norte',
        temperatura_corporal: 38.6,
        frecuencia_cardiaca: 68,
        latitud: -38.8444,
        longitud: -72.2946,
      },
    ]);
    vi.spyOn(api.geocercaService, 'getAll').mockResolvedValue([]);
    vi.spyOn(api.alertaService, 'getAll').mockResolvedValue([]);
    vi.spyOn(api.alertaService, 'getNoLeidas').mockResolvedValue([]);

    const user = userEvent.setup();

    render(
      <MemoryRouter>
        <UserDashboard />
      </MemoryRouter>
    );

    const animalButton = await screen.findByRole('button', { name: /BOV-01/i });
    expect(animalButton.tagName).toBe('BUTTON');
    expect(animalButton).toHaveAttribute('type', 'button');

    animalButton.focus();
    await user.keyboard('{Enter}');
    expect(screen.getByRole('heading', { name: /detalles del animal/i })).toBeInTheDocument();

    const status = screen.getByRole('status');
    expect(status).toHaveTextContent(/conectado/i);

    const closeBtn = screen.getByRole('button', { name: /cerrar detalles del animal/i });
    expect(closeBtn.tagName).toBe('BUTTON');
    await user.click(closeBtn);
    expect(screen.queryByRole('heading', { name: /detalles del animal/i })).not.toBeInTheDocument();
  });

  test('AlertasManager etiqueta filtros/modal y permite cerrar el diálogo sin divs clicables', async () => {
    vi.spyOn(api.alertaService, 'getAll').mockResolvedValue([
      {
        id: 10,
        leido: false,
        eliminada: false,
        alerta_detalle: {
          tipo_alerta: 'TEMPERATURA',
          animal_display_id: 'OVI-02',
          animal_collar: 'COL-002',
          mensaje: 'Temperatura elevada',
          valor_registrado: 40.8,
          timestamp: '2026-12-15T12:00:00Z',
          resuelta: false,
        },
      },
    ]);
    vi.spyOn(api.reporteService, 'getAll').mockResolvedValue([]);

    const user = userEvent.setup();
    render(<AlertasManager />);

    const resolverBtn = await screen.findByRole('button', { name: /resolver/i });
    await user.click(resolverBtn);

    const dialog = screen.getByRole('dialog');
    expect(dialog).toHaveAttribute('aria-modal', 'true');
    expect(screen.getByLabelText(/observaciones/i)).toBeInTheDocument();

    const backdropClose = screen.getByRole('button', { name: /cerrar modal/i });
    expect(backdropClose.tagName).toBe('BUTTON');
    await user.keyboard('{Escape}');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();

    // Verifica también el cierre con el botón de respaldo
    await user.click(resolverBtn);
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /cerrar modal/i }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /historial de reportes/i }));
    expect(screen.getByLabelText(/desde/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/hasta/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/tipo/i)).toBeInTheDocument();
  });

  test('GeofenceEditor etiqueta el formulario de creación y selecciona geocercas con botones reales', async () => {
    vi.spyOn(api.geocercaService, 'getAll').mockResolvedValue([
      {
        id: 1,
        nombre: 'Potrero Sur',
        animales_count: 5,
        activa: true,
        coordenadas: [
          { lat: -38.844, lng: -72.294 },
          { lat: -38.845, lng: -72.294 },
          { lat: -38.845, lng: -72.293 },
        ],
      },
    ]);

    const user = userEvent.setup();
    render(<GeofenceEditor />);

    const selectBtn = await screen.findByRole('button', { name: /potrero sur/i });
    expect(selectBtn.tagName).toBe('BUTTON');
    expect(selectBtn.querySelector('button')).toBeNull();

    await user.click(screen.getByRole('button', { name: /\+ nueva geocerca/i }));
    expect(screen.getByLabelText(/nombre de la geocerca/i)).toBeInTheDocument();
  });

  test('Tablas de administración y campana exponen aria-label en botones de icono', async () => {
    vi.spyOn(api.userService, 'getAll').mockResolvedValue([
      {
        id: 1,
        username: 'operador1',
        email: 'op@camport.cl',
        first_name: 'Ana',
        last_name: 'Soto',
        RUT: '12345678-9',
        is_staff: false,
      },
    ]);
    vi.spyOn(api.animalService, 'getAll').mockResolvedValue([
      {
        collar_id: 'COL-009',
        display_id: 'EQU-09',
        tipo_animal: 'EQUINO',
        raza: 'Chilena',
        edad: 6,
        peso_kg: 410,
        sexo: 'H',
        geocerca_nombre: 'Pradera',
      },
    ]);
    vi.spyOn(api.geocercaService, 'getAll').mockResolvedValue([]);
    vi.spyOn(api.alertaService, 'getAll').mockResolvedValue([
      {
        id: 5,
        leido: false,
        alerta_detalle: {
          tipo_alerta: 'PERIMETRO',
          animal_collar: 'COL-009',
          mensaje: 'Fuera de geocerca',
          timestamp: '2026-12-15T12:00:00Z',
        },
      },
    ]);
    vi.spyOn(api.alertaService, 'getNoLeidas').mockResolvedValue([{ id: 5 }]);

    const user = userEvent.setup();
    render(
      <>
        <NotificationBell />
        <UserTable />
        <AnimalTable />
      </>
    );

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /notificaciones/i })).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /editar usuario operador1/i })).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /eliminar usuario operador1/i })).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /editar animal EQU-09/i })).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /eliminar animal EQU-09/i })).toBeInTheDocument();
    });

    await user.click(screen.getByRole('button', { name: /notificaciones/i }));
    expect(screen.getByRole('button', { name: /cerrar notificaciones/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /marcar alerta.*como leída/i })).toBeInTheDocument();
  });
});
