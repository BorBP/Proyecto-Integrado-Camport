import React, { useState, useEffect } from 'react';
import { MapContainer, TileLayer, Polygon, Marker, Popup, useMapEvents } from 'react-leaflet';
import L from 'leaflet';
import markerIcon2x from 'leaflet/dist/images/marker-icon-2x.png';
import markerIcon from 'leaflet/dist/images/marker-icon.png';
import markerShadow from 'leaflet/dist/images/marker-shadow.png';
import { geocercaService } from '../../services/api';
import Icon from '../common/Icons';
import './GeofenceEditor.css';

// Fix para los iconos de Leaflet
delete L.Icon.Default.prototype._getIconUrl;
L.Icon.Default.mergeOptions({
  iconRetinaUrl: markerIcon2x,
  iconUrl: markerIcon,
  shadowUrl: markerShadow,
});

const GeofenceEditor = () => {
  const [geocercas, setGeocercas] = useState([]);
  const [selectedGeofence, setSelectedGeofence] = useState(null);
  const [editingCoords, setEditingCoords] = useState(null); // Coordenadas temporales mientras se edita
  const [hasChanges, setHasChanges] = useState(false); // Indica si hay cambios sin guardar
  const [editingVertex, setEditingVertex] = useState(null);
  const [showModal, setShowModal] = useState(false);
  const [newCoord, setNewCoord] = useState(null);
  const [message, setMessage] = useState('');
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [newGeofenceName, setNewGeofenceName] = useState('');

  useEffect(() => {
    loadGeocercas();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    // Sincronizar las coordenadas de edición cuando cambia la geocerca seleccionada
    if (selectedGeofence) {
      setEditingCoords(selectedGeofence.coordenadas);
      setHasChanges(false);
    }
  }, [selectedGeofence]);

  useEffect(() => {
    if (!showModal) return undefined;
    const handleKeyDown = (event) => {
      if (event.key === 'Escape') {
        setShowModal(false);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [showModal]);

  const loadGeocercas = async () => {
    try {
      const data = await geocercaService.getAll();
      setGeocercas(data);
      if (data.length > 0 && !selectedGeofence) {
        setSelectedGeofence(data[0]);
        setEditingCoords(data[0].coordenadas);
      }
    } catch (error) {
      console.error('Error loading geocercas:', error);
    }
  };

  const handleVertexDrag = (index, newPosition) => {
    const updatedCoords = [...editingCoords];
    updatedCoords[index] = { lat: newPosition.lat, lng: newPosition.lng };
    setEditingCoords(updatedCoords);
    setHasChanges(true);
  };

  const handleApplyChanges = async () => {
    if (!hasChanges || !editingCoords) {
      setMessage('No hay cambios para aplicar');
      return;
    }

    try {
      setMessage('Aplicando cambios y reposicionando animales…');

      // Actualizar geocerca en el backend
      await geocercaService.update(selectedGeofence.id, {
        ...selectedGeofence,
        coordenadas: editingCoords
      });

      // Recargar geocercas
      await loadGeocercas();

      setHasChanges(false);
      setMessage('Geocerca actualizada. Los animales se reposicionarán automáticamente.');

      // Limpiar mensaje después de 5 segundos
      setTimeout(() => setMessage(''), 5000);
    } catch (error) {
      setMessage('Error al actualizar la geocerca');
      console.error(error);
    }
  };

  const handleCancelChanges = () => {
    if (selectedGeofence) {
      setEditingCoords(selectedGeofence.coordenadas);
      setHasChanges(false);
      setMessage('Cambios descartados');
      setTimeout(() => setMessage(''), 3000);
    }
  };

  const handleMapClick = (latlng) => {
    setNewCoord(latlng);
  };

  const handleSaveVertex = async () => {
    if (!newCoord || editingVertex === null) return;

    try {
      const updatedCoords = [...selectedGeofence.coordenadas];
      updatedCoords[editingVertex] = { lat: newCoord.lat, lng: newCoord.lng };

      await geocercaService.update(selectedGeofence.id, {
        ...selectedGeofence,
        coordenadas: updatedCoords
      });

      setMessage('Vértice actualizado correctamente');
      setShowModal(false);
      setEditingVertex(null);
      setNewCoord(null);
      loadGeocercas();
    } catch (error) {
      setMessage('Error al actualizar el vértice');
      console.error(error);
    }
  };

  const handleCreateGeofence = async () => {
    if (!newGeofenceName.trim()) {
      alert('Ingrese un nombre para la geocerca');
      return;
    }

    try {
      // Coordenadas por defecto para una nueva geocerca
      const defaultCoords = [
        { lat: -38.8440, lng: -72.2946 },
        { lat: -38.8450, lng: -72.2946 },
        { lat: -38.8450, lng: -72.2936 },
        { lat: -38.8440, lng: -72.2936 }
      ];

      await geocercaService.create({
        nombre: newGeofenceName,
        coordenadas: defaultCoords,
        activa: true
      });

      setMessage('Geocerca creada correctamente');
      setShowCreateForm(false);
      setNewGeofenceName('');
      loadGeocercas();
    } catch (error) {
      setMessage('Error al crear la geocerca');
      console.error(error);
    }
  };

  const handleDeleteGeofence = async (id) => {
    if (!window.confirm('¿Está seguro de eliminar esta geocerca?')) return;

    try {
      await geocercaService.delete(id);
      setMessage('Geocerca eliminada correctamente');
      setSelectedGeofence(null);
      loadGeocercas();
    } catch (error) {
      setMessage('Error al eliminar la geocerca');
      console.error(error);
    }
  };

  const handleToggleActive = async (geocerca) => {
    try {
      await geocercaService.update(geocerca.id, {
        ...geocerca,
        activa: !geocerca.activa
      });
      setMessage(`Geocerca ${geocerca.activa ? 'desactivada' : 'activada'} correctamente`);
      loadGeocercas();
    } catch (error) {
      setMessage('Error al cambiar el estado de la geocerca');
      console.error(error);
    }
  };

  return (
    <div className="geofence-container">
      <h2>Editor de Geocercas - CAMPORT</h2>
      <p className="description">
        Gestione las geocercas del sistema. Puede crear múltiples geocercas, editarlas y asignarlas a animales.
      </p>

      <div className="geofence-controls">
        <div className="geofence-list">
          <h3>
            Geocercas Disponibles (<span className="tabular-nums">{geocercas.length}</span>)
          </h3>
          <button
            type="button"
            onClick={() => setShowCreateForm(!showCreateForm)}
            className="btn-create"
          >
            + Nueva Geocerca
          </button>

          {showCreateForm && (
            <div className="create-form">
              <label htmlFor="new-geofence-name" className="create-form-label">
                Nombre de la geocerca
              </label>
              <input
                id="new-geofence-name"
                type="text"
                placeholder="Ej. Potrero Norte…"
                value={newGeofenceName}
                onChange={(e) => setNewGeofenceName(e.target.value)}
              />
              <div className="create-form-actions">
                <button type="button" onClick={handleCreateGeofence} className="btn-save">
                  Crear
                </button>
                <button
                  type="button"
                  onClick={() => setShowCreateForm(false)}
                  className="btn-cancel"
                >
                  Cancelar
                </button>
              </div>
            </div>
          )}

          <div className="geocercas-grid">
            {geocercas.map(g => (
              <article
                key={g.id}
                className={`geocerca-card ${selectedGeofence?.id === g.id ? 'selected' : ''}`}
              >
                <button
                  type="button"
                  className="geocerca-card-select"
                  aria-pressed={selectedGeofence?.id === g.id}
                  onClick={() => setSelectedGeofence(g)}
                >
                  <span className="geocerca-card-title">{g.nombre}</span>
                  <span className="geocerca-card-meta tabular-nums">
                    Animales: {g.animales_count || 0}
                  </span>
                  <span className="geocerca-card-meta">
                    Estado:{' '}
                    <span className={`badge ${g.activa ? 'active' : 'inactive'}`}>
                      {g.activa ? 'Activa' : 'Inactiva'}
                    </span>
                  </span>
                  <span className="geocerca-card-meta tabular-nums">
                    Puntos: {g.coordenadas?.length || 0}
                  </span>
                </button>
                <div className="card-actions">
                  <button
                    type="button"
                    onClick={() => handleToggleActive(g)}
                    className="btn-toggle"
                  >
                    <Icon name="power" size={14} />
                    <span>{g.activa ? 'Desactivar' : 'Activar'}</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDeleteGeofence(g.id)}
                    className="btn-delete"
                  >
                    <Icon name="trash" size={14} />
                    <span>Eliminar</span>
                  </button>
                </div>
              </article>
            ))}
          </div>
        </div>

        {selectedGeofence && editingCoords && (
          <div className="geofence-editor">
            <h3>Editando: {selectedGeofence.nombre}</h3>
            <p className="info">
              <Icon name="move" size={15} />
              <span>
                Arrastra los marcadores (puntos rojos) para editar la geocerca.
                Luego presiona &ldquo;Aplicar Cambios&rdquo; para guardar.
              </span>
            </p>

            {hasChanges && (
              <div className="changes-warning" role="status">
                <Icon name="alert" size={16} />
                <span>
                  Hay cambios sin guardar. Los animales se reposicionarán al aplicar cambios.
                </span>
              </div>
            )}

            <div className="editor-actions">
              <button
                type="button"
                onClick={handleApplyChanges}
                className="btn-apply-changes"
                disabled={!hasChanges}
              >
                <Icon name="check" size={15} />
                <span>Aplicar Cambios y Actualizar Animales</span>
              </button>
              <button
                type="button"
                onClick={handleCancelChanges}
                className="btn-cancel-changes"
                disabled={!hasChanges}
              >
                <Icon name="x" size={15} />
                <span>Descartar Cambios</span>
              </button>
            </div>

            <div className="map-editor">
              <MapContainer
                center={[-38.8444, -72.2946]}
                zoom={14}
                style={{ height: '400px', width: '100%' }}
              >
                <TileLayer
                  url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                />

                {/* Polígono con coordenadas temporales */}
                <Polygon
                  positions={editingCoords.map(c => [c.lat, c.lng])}
                  pathOptions={{
                    color: hasChanges ? '#d97706' : '#1d4ed8',
                    fillOpacity: 0.2,
                    weight: hasChanges ? 3 : 2
                  }}
                />

                {/* Marcadores arrastrables */}
                {editingCoords.map((coord, index) => {
                  const vertexIcon = new L.Icon({
                    iconUrl: 'data:image/svg+xml;base64,' + btoa(`
                      <svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 20 20">
                        <circle cx="10" cy="10" r="8" fill="#dc2626" stroke="white" stroke-width="2"/>
                        <text x="10" y="14" text-anchor="middle" fill="white" font-size="10" font-weight="bold">${index + 1}</text>
                      </svg>
                    `),
                    iconSize: [20, 20],
                    iconAnchor: [10, 10],
                  });

                  return (
                    <Marker
                      key={index}
                      position={[coord.lat, coord.lng]}
                      draggable={true}
                      icon={vertexIcon}
                      eventHandlers={{
                        dragend: (e) => {
                          const newPos = e.target.getLatLng();
                          handleVertexDrag(index, newPos);
                        }
                      }}
                    >
                      <Popup>
                        Vértice {index + 1}<br />
                        Lat: {coord.lat.toFixed(6)}<br />
                        Lng: {coord.lng.toFixed(6)}<br />
                        <small>Arrastra para mover</small>
                      </Popup>
                    </Marker>
                  );
                })}
              </MapContainer>
            </div>

            <div className="coords-list tabular-nums">
              <h4>Coordenadas del Perímetro:</h4>
              {editingCoords.map((coord, index) => (
                <div key={index} className="coord-item">
                  <span>Punto {index + 1}:</span>
                  <span>Lat: {coord.lat.toFixed(6)}, Lng: {coord.lng.toFixed(6)}</span>
                  {hasChanges && <span className="modified-badge">modificado</span>}
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {message && (
        <div className="message-info" role="status" aria-live="polite">
          <span>{message}</span>
          <button
            type="button"
            onClick={() => setMessage('')}
            aria-label="Cerrar mensaje"
          >
            <Icon name="x" size={16} />
          </button>
        </div>
      )}

      {/* Modal para editar vértice */}
      {showModal && (
        <div
          className="modal-overlay"
          role="dialog"
          aria-modal="true"
          aria-labelledby="modal-vertex-title"
        >
          <button
            type="button"
            className="modal-backdrop-dismiss"
            aria-label="Cerrar modal"
            onClick={() => setShowModal(false)}
          />
          <div className="modal-content">
            <h3 id="modal-vertex-title">Editar Vértice {editingVertex + 1}</h3>
            <p>Haga clic en el mapa para seleccionar la nueva ubicación</p>

            <div className="mini-map">
              <MapContainer
                center={selectedGeofence.coordenadas[editingVertex]
                  ? [selectedGeofence.coordenadas[editingVertex].lat, selectedGeofence.coordenadas[editingVertex].lng]
                  : [-38.8444, -72.2946]
                }
                zoom={15}
                style={{ height: '300px', width: '100%' }}
              >
                <TileLayer
                  url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                />
                <MapClickHandler onClick={handleMapClick} />

                {newCoord && (
                  <Marker position={[newCoord.lat, newCoord.lng]}>
                    <Popup>Nueva ubicación</Popup>
                  </Marker>
                )}
              </MapContainer>
            </div>

            {newCoord && (
              <div className="new-coord-info tabular-nums">
                <p><strong>Nueva coordenada seleccionada:</strong></p>
                <p>Lat: {newCoord.lat.toFixed(6)}, Lng: {newCoord.lng.toFixed(6)}</p>
              </div>
            )}

            <div className="modal-actions">
              <button
                type="button"
                onClick={handleSaveVertex}
                className="btn-save"
                disabled={!newCoord}
              >
                Guardar
              </button>
              <button
                type="button"
                onClick={() => setShowModal(false)}
                className="btn-cancel"
              >
                Cancelar
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

// Componente auxiliar para capturar clics en el mapa
function MapClickHandler({ onClick }) {
  useMapEvents({
    click(e) {
      onClick(e.latlng);
    },
  });
  return null;
}

export default GeofenceEditor;
