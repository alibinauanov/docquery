import { renderHook } from '@testing-library/react';
import { useSessions } from '@/hooks/useSessions';

jest.mock('axios');

describe('useSessions hook', () => {
  test('initializes with empty sessions', () => {
    const { result } = renderHook(() => useSessions('test-token'));
    
    expect(result.current.sessions).toEqual([]);
  });

  test('has create session function', () => {
    const { result } = renderHook(() => useSessions('test-token'));
    
    expect(typeof result.current.create).toBe('function');
  });

  test('has delete session function', () => {
    const { result } = renderHook(() => useSessions('test-token'));
    
    expect(typeof result.current.remove).toBe('function');
  });
});
