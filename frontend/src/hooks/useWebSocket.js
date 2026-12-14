import { useState, useEffect, useCallback, useRef } from 'react';
import ReconnectingWebSocket from 'reconnecting-websocket';

const AUTH_CLOSE_CODES = new Set([4001, 4003]);

const useWebSocket = (url, { token, onAuthError } = {}) => {
  const [socket, setSocket] = useState(null);
  const [isConnected, setIsConnected] = useState(false);
  const [lastMessage, setLastMessage] = useState(null);
  const onAuthErrorRef = useRef(onAuthError);

  useEffect(() => {
    onAuthErrorRef.current = onAuthError;
  }, [onAuthError]);

  useEffect(() => {
    if (!url || !token) {
      setIsConnected(false);
      setSocket(null);
      return undefined;
    }

    // El JWT viaja en el subprotocolo para no exponerlo en la URL ni en logs
    const ws = new ReconnectingWebSocket(url, ['bearer', token]);

    ws.addEventListener('open', () => {
      setIsConnected(true);
    });

    ws.addEventListener('close', (event) => {
      setIsConnected(false);
      if (AUTH_CLOSE_CODES.has(event.code)) {
        // Evita reintentos infinitos con un token vencido o rechazado
        ws.close();
        if (onAuthErrorRef.current) {
          onAuthErrorRef.current(event.code);
        }
      }
    });

    ws.addEventListener('message', (event) => {
      try {
        const data = JSON.parse(event.data);
        setLastMessage(data);
      } catch (error) {
        console.error('Error parsing message:', error);
      }
    });

    ws.addEventListener('error', (error) => {
      console.error('WebSocket error:', error);
    });

    setSocket(ws);

    return () => {
      ws.close();
    };
  }, [url, token]);

  const sendMessage = useCallback((data) => {
    if (socket && isConnected) {
      socket.send(JSON.stringify(data));
    }
  }, [socket, isConnected]);

  return { isConnected, lastMessage, sendMessage };
};

export default useWebSocket;
