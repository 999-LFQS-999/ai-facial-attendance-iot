import React, { useState } from 'react';
import { APP_MODE, dataAdapter } from '../services/dataAdapter.js';
import { AuthContext } from './authState.js';

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);

  const loginWithRole = async (role) => {
    if (APP_MODE !== 'showcase') {
      throw new Error('Cambio directo de rol solo disponible en Modo Showcase');
    }
    const res = await dataAdapter.loginWithDemoRole(role);
    setUser(res.user);
    return res.user;
  };

  const loginWithCredentials = async (email, password) => {
    const res = await dataAdapter.loginCredentials(email, password);
    setUser(res.user);
    return res.user;
  };

  const logout = () => {
    if (typeof dataAdapter.setToken === 'function') {
      dataAdapter.setToken(null);
    }
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, mode: APP_MODE, loginWithRole, loginWithCredentials, logout }}>
      {children}
    </AuthContext.Provider>
  );
}
