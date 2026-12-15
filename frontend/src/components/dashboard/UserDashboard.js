import React, { useState, useEffect, useCallback } from 'react';
import { useAuth } from '../../context/AuthContext';
import { useNavigate } from 'react-router-dom';
import useWebSocket from '../../hooks/useWebSocket';
import { WS_URL } from '../../config/env';
import { animalService, geocercaService } from '../../services/api';
import MapComponent from '../map/MapContainer';
import NotificationBell from './NotificationBell';
import AlertasManager from './AlertasManager';
import Icon, { getAnimalIconName } from '../common/Icons';
import './UserDashboard.css';

const UserDashboard = () => {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [animales, setAnimales] = useState([]);
  const [geocercas, setGeocercas] = useState([]);
  const [selectedAnimal, setSelectedAnimal] = useState(null);
  const [activeView, setActiveView] = useState('mapa'); // 'mapa' o 'alertas'
  const token = localStorage.getItem('token');

  const handleAuthError = useCallback(() => {
    logout();
    navigate('/login');
  }, [logout, navigate]);

  const { lastMessage, isConnected } = useWebSocket(WS_URL, {
    token,
    onAuthError: handleAuthError,
  });

  useEffect(() => {
    loadData();
  }, []);

  useEffect(() => {
    if (lastMessage) {
      updateAnimalData(lastMessage);
    }
  }, [lastMessage]);

  const loadData = async () => {
    try {
      const [animalesData, geocercasData] = await Promise.all([
        animalService.getAll(),
        geocercaService.getAll().catch(() => [])
      ]);

      setAnimales(animalesData);
      setGeocercas(geocercasData);
    } catch (error) {
      console.error('Error loading data:', error);
    }
  };

  const updateAnimalData = (telemetriaData) => {
    if (!telemetriaData || !telemetriaData.collar_id) {
      return;
    }

    const patch = {
      latitud: telemetriaData.latitud,
      longitud: telemetriaData.longitud,
      temperatura_corporal: telemetriaData.temperatura_corporal,
      frecuencia_cardiaca: telemetriaData.frecuencia_cardiaca,
    };

    setAnimales(prevAnimales =>
      prevAnimales.map(animal =>
        animal.collar_id === telemetriaData.collar_id
          ? { ...animal, ...patch }
          : animal
      )
    );

    // Mantiene sincronizado el panel de detalle abierto con los datos en vivo
    setSelectedAnimal(prev =>
      prev && prev.collar_id === telemetriaData.collar_id
        ? { ...prev, ...patch }
        : prev
    );
  };

  return (
    <div className="dashboard-container">
      <header className="dashboard-header">
        <h1 className="dashboard-title">
          <Icon name="cow" size={24} />
          <span>CAMPORT - Monitor de Ganado en Tiempo Real</span>
        </h1>
        <div className="header-actions">
          <div
            className={`connection-status ${isConnected ? 'connected' : 'disconnected'}`}
            role="status"
            aria-live="polite"
          >
            <Icon name={isConnected ? 'check' : 'alert'} size={14} />
            <span>{isConnected ? 'Conectado' : 'Desconectado'}</span>
          </div>

          <div className="view-selector">
            <button
              type="button"
              className={`view-btn ${activeView === 'mapa' ? 'active' : ''}`}
              aria-pressed={activeView === 'mapa'}
              onClick={() => setActiveView('mapa')}
            >
              <Icon name="map" size={16} />
              <span>Mapa</span>
            </button>
            <button
              type="button"
              className={`view-btn ${activeView === 'alertas' ? 'active' : ''}`}
              aria-pressed={activeView === 'alertas'}
              onClick={() => setActiveView('alertas')}
            >
              <Icon name="clipboard" size={16} />
              <span>Alertas/Reportes</span>
            </button>
          </div>

          <NotificationBell />
          {user?.is_staff && (
            <button type="button" onClick={() => navigate('/admin')} className="btn-admin">
              <Icon name="settings" size={16} />
              <span>Admin</span>
            </button>
          )}
          <div className="user-info">
            <Icon name="user" size={15} />
            <span>{user?.username}</span>
            {user?.is_staff && <span className="admin-badge">Admin</span>}
          </div>
          <button type="button" onClick={logout} className="btn-logout">
            Cerrar Sesión
          </button>
        </div>
      </header>

      <main className="dashboard-content">
        {activeView === 'mapa' ? (
          <>
            <aside className="sidebar">
              <h3>
                Animales Monitoreados (<span className="tabular-nums">{animales.length}</span>)
              </h3>
              <div className="animal-list">
                {animales.map(animal => (
                  <button
                    type="button"
                    key={animal.collar_id}
                    className={`animal-card ${selectedAnimal?.collar_id === animal.collar_id ? 'selected' : ''}`}
                    aria-pressed={selectedAnimal?.collar_id === animal.collar_id}
                    onClick={() => setSelectedAnimal(animal)}
                  >
                    <span className="animal-icon-badge" aria-hidden="true">
                      <Icon name={getAnimalIconName(animal.tipo_animal)} size={24} />
                    </span>
                    <span className="animal-info">
                      <strong className="animal-name">{animal.display_id || animal.collar_id}</strong>
                      <span className="animal-meta">{animal.tipo_animal} - {animal.raza}</span>
                      {animal.geocerca_nombre && (
                        <span className="geocerca-info">
                          <Icon name="pin" size={13} />
                          <span>{animal.geocerca_nombre}</span>
                        </span>
                      )}
                      <span className="vitals tabular-nums">
                        <span className="vital-item">
                          <Icon name="thermometer" size={13} />
                          <span>{animal.temperatura_corporal ? `${animal.temperatura_corporal}°C` : 'N/A'}</span>
                        </span>
                        <span className="vital-item">
                          <Icon name="heart" size={13} />
                          <span>{animal.frecuencia_cardiaca ? `${animal.frecuencia_cardiaca} lpm` : 'N/A'}</span>
                        </span>
                      </span>
                    </span>
                  </button>
                ))}
              </div>
            </aside>

            <section className="map-section" aria-label="Mapa de animales en tiempo real">
              <MapComponent
                animales={animales}
                geocercas={geocercas}
                onAnimalClick={setSelectedAnimal}
              />
            </section>

            {selectedAnimal && (
              <aside className="details-panel" aria-label="Detalles del animal seleccionado">
                <div className="panel-header">
                  <h3>Detalles del Animal</h3>
                  <button
                    type="button"
                    onClick={() => setSelectedAnimal(null)}
                    className="btn-close"
                    aria-label="Cerrar detalles del animal"
                  >
                    <Icon name="x" size={18} />
                  </button>
                </div>
                <div className="panel-content tabular-nums">
                  <h4>{selectedAnimal.display_id || selectedAnimal.collar_id}</h4>
                  <p><strong>Collar ID:</strong> {selectedAnimal.collar_id}</p>
                  <p><strong>Tipo:</strong> {selectedAnimal.tipo_animal}</p>
                  <p><strong>Raza:</strong> {selectedAnimal.raza}</p>
                  <p><strong>Edad:</strong> {selectedAnimal.edad} años</p>
                  <p><strong>Peso:</strong> {selectedAnimal.peso_kg} kg</p>
                  <p><strong>Sexo:</strong> {selectedAnimal.sexo === 'M' ? 'Macho' : 'Hembra'}</p>
                  <p><strong>Color:</strong> {selectedAnimal.color}</p>
                  {selectedAnimal.geocerca_nombre && (
                    <p><strong>Geocerca Asignada:</strong> {selectedAnimal.geocerca_nombre}</p>
                  )}
                  <hr />
                  <h4>Telemetría Actual</h4>
                  <p><strong>Temperatura:</strong> {selectedAnimal.temperatura_corporal ? `${selectedAnimal.temperatura_corporal}°C` : 'N/A'}</p>
                  <p><strong>Frecuencia Cardíaca:</strong> {selectedAnimal.frecuencia_cardiaca ? `${selectedAnimal.frecuencia_cardiaca} lpm` : 'N/A'}</p>
                  <p><strong>Ubicación:</strong> {selectedAnimal.latitud ? `${selectedAnimal.latitud.toFixed(4)}, ${selectedAnimal.longitud.toFixed(4)}` : 'N/A'}</p>
                </div>
              </aside>
            )}
          </>
        ) : (
          <div className="alertas-view">
            <AlertasManager />
          </div>
        )}
      </main>
    </div>
  );
};

export default UserDashboard;
