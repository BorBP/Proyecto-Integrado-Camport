import React, { useState, useEffect } from 'react';
import { userService } from '../../services/api';
import Icon from '../common/Icons';
import './Tables.css';

const UserTable = () => {
  const [users, setUsers] = useState([]);
  const [showForm, setShowForm] = useState(false);
  const [editing, setEditing] = useState(null);
  const [formData, setFormData] = useState({
    username: '',
    email: '',
    first_name: '',
    last_name: '',
    RUT: '',
    domicilio: '',
    sexo: 'M',
    fecha_nacimiento: '',
    is_staff: false,
    password: ''
  });

  useEffect(() => {
    loadUsers();
  }, []);

  const loadUsers = async () => {
    try {
      const data = await userService.getAll();
      setUsers(data);
    } catch (error) {
      console.error('Error loading users:', error);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    try {
      if (editing) {
        await userService.update(editing, formData);
      } else {
        await userService.create(formData);
      }
      loadUsers();
      resetForm();
    } catch (error) {
      console.error('Error saving user:', error);
      alert('Error al guardar usuario');
    }
  };

  const handleEdit = (user) => {
    setEditing(user.id);
    setFormData({ ...user, password: '' });
    setShowForm(true);
  };

  const handleDelete = async (id) => {
    if (window.confirm('¿Está seguro de eliminar este usuario?')) {
      try {
        await userService.delete(id);
        loadUsers();
      } catch (error) {
        console.error('Error deleting user:', error);
      }
    }
  };

  const resetForm = () => {
    setShowForm(false);
    setEditing(null);
    setFormData({
      username: '',
      email: '',
      first_name: '',
      last_name: '',
      RUT: '',
      domicilio: '',
      sexo: 'M',
      fecha_nacimiento: '',
      is_staff: false,
      password: ''
    });
  };

  return (
    <div className="table-container">
      <div className="table-header">
        <h2>Gestión de Usuarios</h2>
        <button type="button" onClick={() => setShowForm(!showForm)} className="btn-add">
          {showForm ? 'Cancelar' : '+ Nuevo Usuario'}
        </button>
      </div>

      {showForm && (
        <form onSubmit={handleSubmit} className="form-card">
          <div className="form-row">
            <div className="form-group">
              <label htmlFor="user-username">Usuario*</label>
              <input
                id="user-username"
                type="text"
                autoComplete="username"
                spellCheck={false}
                value={formData.username}
                onChange={(e) => setFormData({ ...formData, username: e.target.value })}
                required
              />
            </div>
            <div className="form-group">
              <label htmlFor="user-email">Email*</label>
              <input
                id="user-email"
                type="email"
                autoComplete="email"
                spellCheck={false}
                value={formData.email}
                onChange={(e) => setFormData({ ...formData, email: e.target.value })}
                required
              />
            </div>
          </div>

          <div className="form-row">
            <div className="form-group">
              <label htmlFor="user-first-name">Nombre</label>
              <input
                id="user-first-name"
                type="text"
                autoComplete="given-name"
                value={formData.first_name}
                onChange={(e) => setFormData({ ...formData, first_name: e.target.value })}
              />
            </div>
            <div className="form-group">
              <label htmlFor="user-last-name">Apellido</label>
              <input
                id="user-last-name"
                type="text"
                autoComplete="family-name"
                value={formData.last_name}
                onChange={(e) => setFormData({ ...formData, last_name: e.target.value })}
              />
            </div>
          </div>

          <div className="form-row">
            <div className="form-group">
              <label htmlFor="user-rut">RUT*</label>
              <input
                id="user-rut"
                type="text"
                spellCheck={false}
                value={formData.RUT}
                onChange={(e) => setFormData({ ...formData, RUT: e.target.value })}
                required
              />
            </div>
            <div className="form-group">
              <label htmlFor="user-birth-date">Fecha de Nacimiento*</label>
              <input
                id="user-birth-date"
                type="date"
                value={formData.fecha_nacimiento}
                onChange={(e) => setFormData({ ...formData, fecha_nacimiento: e.target.value })}
                required
              />
            </div>
          </div>

          <div className="form-row">
            <div className="form-group">
              <label htmlFor="user-address">Domicilio*</label>
              <input
                id="user-address"
                type="text"
                autoComplete="street-address"
                value={formData.domicilio}
                onChange={(e) => setFormData({ ...formData, domicilio: e.target.value })}
                required
              />
            </div>
            <div className="form-group">
              <label htmlFor="user-sex">Sexo*</label>
              <select
                id="user-sex"
                value={formData.sexo}
                onChange={(e) => setFormData({ ...formData, sexo: e.target.value })}
                required
              >
                <option value="M">Masculino</option>
                <option value="F">Femenino</option>
                <option value="O">Otro</option>
              </select>
            </div>
          </div>

          <div className="form-row">
            <div className="form-group">
              <label htmlFor="user-password">Contraseña{editing ? '' : '*'}</label>
              <input
                id="user-password"
                type="password"
                autoComplete="new-password"
                value={formData.password}
                onChange={(e) => setFormData({ ...formData, password: e.target.value })}
                required={!editing}
              />
            </div>
            <div className="form-group">
              <label className="checkbox-label" htmlFor="user-is-staff">
                <input
                  id="user-is-staff"
                  type="checkbox"
                  checked={formData.is_staff}
                  onChange={(e) => setFormData({ ...formData, is_staff: e.target.checked })}
                />
                <span>Es Administrador</span>
              </label>
            </div>
          </div>

          <div className="form-actions">
            <button type="submit" className="btn-save">
              {editing ? 'Actualizar' : 'Crear'}
            </button>
            <button type="button" onClick={resetForm} className="btn-cancel">
              Cancelar
            </button>
          </div>
        </form>
      )}

      <div className="table-scroll">
        <table className="data-table">
          <thead>
            <tr>
              <th>Usuario</th>
              <th>Email</th>
              <th>Nombre</th>
              <th>RUT</th>
              <th>Rol</th>
              <th>Acciones</th>
            </tr>
          </thead>
          <tbody>
            {users.map(user => (
              <tr key={user.id}>
                <td>{user.username}</td>
                <td>{user.email}</td>
                <td>{user.first_name} {user.last_name}</td>
                <td className="tabular-nums">{user.RUT}</td>
                <td>
                  <span className={`badge ${user.is_staff ? 'badge-admin' : 'badge-user'}`}>
                    {user.is_staff ? 'Admin' : 'Usuario'}
                  </span>
                </td>
                <td>
                  <div className="table-actions">
                    <button
                      type="button"
                      onClick={() => handleEdit(user)}
                      className="btn-edit"
                      aria-label={`Editar usuario ${user.username}`}
                    >
                      <Icon name="edit" size={16} />
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDelete(user.id)}
                      className="btn-delete"
                      aria-label={`Eliminar usuario ${user.username}`}
                    >
                      <Icon name="trash" size={16} />
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};

export default UserTable;
