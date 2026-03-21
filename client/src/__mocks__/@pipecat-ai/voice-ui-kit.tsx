import React from 'react';

export const ConnectButton = ({ onConnect, onDisconnect }: any) => (
  <button onClick={onConnect}>Connect</button>
);

export const ClientStatus = () => <div data-testid="client-status" />;

export const TranscriptOverlay = () => null;

export const Button = ({ children, disabled, onMouseDown, onMouseUp, onTouchStart, onTouchEnd, className, onClick }: any) => (
  <button
    disabled={disabled}
    onMouseDown={onMouseDown}
    onMouseUp={onMouseUp}
    onTouchStart={onTouchStart}
    onTouchEnd={onTouchEnd}
    className={className}
    onClick={onClick}
  >
    {children}
  </button>
);

export const PipecatAppBase = ({ children }: any) => {
  if (typeof children === 'function') {
    return children({ handleConnect: jest.fn(), handleDisconnect: jest.fn(), error: null });
  }
  return children;
};

export const ThemeProvider = ({ children }: any) => children;
