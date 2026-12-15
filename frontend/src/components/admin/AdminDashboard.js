import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import UserTable from './UserTable';
import AnimalTable from './AnimalTable';
import GeofenceEditor from './GeofenceEditor';
import Icon from '../common/Icons';
import './AdminDashboard.css';

const AdminDashboard = () => {
  const { user, logout } = useAuth();
  const [activeTab, setActiveTab] = useState('users');
  const navigate = useNavigate();

  return (
    <div className="admin-container">
      <header className="admin-header">
        <h1 className="admin-title">
          <Icon name="settings" size={24} />
          <span>Panel de Administración</span>
        </h1>
        <div className="header-actions">
          <button type="button" onClick={() => navigate('/')} className="btn-dashboard">
            Dashboard
          </button>
          <span className="user-info">
            <Icon name="user" size={15} />
            <span>{user?.username}</span>
          </span>
          <button type="button" onClick={logout} className="btn-logout">
            Cerrar Sesión
          </button>
        </div>
      </header>

      <main className="admin-content">
        <div className="tabs">
          <button
            type="button"
            className={`tab ${activeTab === 'users' ? 'active' : ''}`}
            aria-pressed={activeTab === 'users'}
            onClick={() => setActiveTab('users')}
          >
            <Icon name="users" size={16} />
            <span>Usuarios</span>
          </button>
          <button
            type="button"
            className={`tab ${activeTab === 'animals' ? 'active' : ''}`}
            aria-pressed={activeTab === 'animals'}
            onClick={() => setActiveTab('animals')}
          >
            <Icon name="cow" size={16} />
            <span>Ganado</span>
          </button>
          <button
            type="button"
            className={`tab ${activeTab === 'geofence' ? 'active' : ''}`}
            aria-pressed={activeTab === 'geofence'}
            onClick={() => setActiveTab('geofence')}
          >
            <Icon name="map" size={16} />
            <span>Geocerca</span>
          </button>
        </div>

        <div className="tab-content">
          {activeTab === 'users' && <UserTable />}
          {activeTab === 'animals' && <AnimalTable />}
          {activeTab === 'geofence' && <GeofenceEditor />}
        </div>
      </main>
    </div>
  );
};

export default AdminDashboard;
