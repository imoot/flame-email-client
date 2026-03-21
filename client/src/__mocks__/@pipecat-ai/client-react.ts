export const usePipecatClient = jest.fn(() => ({
  sendClientMessage: jest.fn(),
  state: 'ready',
}));
export const PipecatProvider = ({ children }: any) => children;
