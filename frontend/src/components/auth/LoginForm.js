import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { DEMO_MODE } from '../../config/env';
import Icon from '../common/Icons';
import '../demo/DemoSession.css';
import './LoginForm.css';

const LoginForm = () => {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const { login, demoLogin } = useAuth();
  const navigate = useNavigate();

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    const result = await login(username, password);

    if (result.success) {
      navigate('/');
    } else {
      setError(result.error.detail || 'Error al iniciar sesión');
    }

    setLoading(false);
  };

  const handleDemo = async (rol) => {
    setError('');
    setLoading(true);

    const result = await demoLogin(rol);

    if (result.success) {
      navigate('/');
    } else {
      setError('La demo está iniciando. Espera unos segundos e intenta de nuevo.');
    }

    setLoading(false);
  };

  return (
    <main className="login-container">
      <div className="login-card">
        <h2 className="login-title">
          <Icon name="cow" size={24} />
          <span>Sistema de Monitoreo de Ganado</span>
        </h2>
        {DEMO_MODE && (
          <div className="demo-access">
            <p>Prueba el sistema sin registrarte. La primera carga puede tardar unos segundos.</p>
            <button type="button" disabled={loading} onClick={() => handleDemo('administrador')}>
              Entrar como administrador
            </button>
            <button type="button" disabled={loading} onClick={() => handleDemo('trabajador')}>
              Entrar como trabajador
            </button>
          </div>
        )}
        <form onSubmit={handleSubmit}>
          <div className="form-group">
            <label htmlFor="login-username">Usuario:</label>
            <input
              id="login-username"
              name="username"
              type="text"
              autoComplete="username"
              spellCheck={false}
              autoCapitalize="none"
              autoCorrect="off"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              required
              placeholder="Ingrese su usuario…"
            />
          </div>
          <div className="form-group">
            <label htmlFor="login-password">Contraseña:</label>
            <input
              id="login-password"
              name="password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              placeholder="Ingrese su contraseña…"
            />
          </div>
          {error && (
            <div className="error-message" role="alert">
              {error}
            </div>
          )}
          <button type="submit" className="login-submit" disabled={loading}>
            {loading ? 'Ingresando…' : 'Iniciar Sesión'}
          </button>
        </form>
      </div>
    </main>
  );
};

export default LoginForm;
