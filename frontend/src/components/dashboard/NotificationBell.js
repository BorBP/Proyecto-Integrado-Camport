import React, { useState, useEffect } from 'react';
import { alertaService } from '../../services/api';
import Icon from '../common/Icons';
import './NotificationBell.css';

const NotificationBell = () => {
  const [alertas, setAlertas] = useState([]);
  const [showDropdown, setShowDropdown] = useState(false);
  const [noLeidas, setNoLeidas] = useState(0);

  useEffect(() => {
    loadAlertas();
    const interval = setInterval(loadAlertas, 10000); // Actualizar cada 10 segundos
    return () => clearInterval(interval);
  }, []);

  const loadAlertas = async () => {
    try {
      const [todasAlertas, alertasNoLeidas] = await Promise.all([
        alertaService.getAll(),
        alertaService.getNoLeidas()
      ]);
      setAlertas(todasAlertas);
      setNoLeidas(alertasNoLeidas.length);
    } catch (error) {
      console.error('Error loading alertas:', error);
    }
  };

  const marcarLeida = async (id) => {
    try {
      await alertaService.marcarLeida(id);
      loadAlertas();
    } catch (error) {
      console.error('Error marking alerta as read:', error);
    }
  };

  const getTipoColor = (tipo) => {
    switch (tipo) {
      case 'TEMPERATURA':
        return '#d97706';
      case 'FRECUENCIA':
        return '#dc2626';
      case 'PERIMETRO':
        return '#1d4ed8';
      default:
        return '#475569';
    }
  };

  return (
    <div className="notification-bell">
      <button
        type="button"
        className="bell-button"
        onClick={() => setShowDropdown(!showDropdown)}
        aria-label={noLeidas > 0 ? `Notificaciones (${noLeidas} sin leer)` : 'Notificaciones'}
        aria-expanded={showDropdown}
      >
        <Icon name="bell" size={20} />
        {noLeidas > 0 && <span className="badge tabular-nums">{noLeidas}</span>}
      </button>

      {showDropdown && (
        <div className="notification-dropdown" role="region" aria-label="Notificaciones recientes">
          <div className="dropdown-header">
            <h4>Notificaciones</h4>
            <button
              type="button"
              onClick={() => setShowDropdown(false)}
              aria-label="Cerrar notificaciones"
            >
              <Icon name="x" size={16} />
            </button>
          </div>
          <div className="notification-list">
            {alertas.length === 0 ? (
              <div className="no-notifications">No hay notificaciones</div>
            ) : (
              alertas.slice(0, 10).map((alerta) => (
                <div
                  key={alerta.id}
                  className={`notification-item ${alerta.leido ? 'read' : 'unread'}`}
                >
                  <div
                    className="tipo-indicator"
                    style={{ backgroundColor: getTipoColor(alerta.alerta_detalle.tipo_alerta) }}
                  />
                  <div className="notification-content">
                    <strong>{alerta.alerta_detalle.animal_collar}</strong>
                    <p>{alerta.alerta_detalle.mensaje}</p>
                    <small className="tabular-nums">
                      {new Date(alerta.alerta_detalle.timestamp).toLocaleString()}
                    </small>
                  </div>
                  {!alerta.leido && (
                    <button
                      type="button"
                      className="btn-mark-read"
                      onClick={() => marcarLeida(alerta.id)}
                      aria-label={`Marcar alerta de ${alerta.alerta_detalle.animal_collar} como leída`}
                    >
                      <Icon name="check" size={14} />
                    </button>
                  )}
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
};

export default NotificationBell;
