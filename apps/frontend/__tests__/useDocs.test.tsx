import { renderHook, act } from '@testing-library/react';
import { useDocs } from '@/hooks/useDocs';

// Mock axios
jest.mock('axios');

describe('useDocs hook', () => {
  test('initializes with empty documents', () => {
    const { result } = renderHook(() => useDocs('test-token'));
    
    expect(result.current.documents).toEqual([]);
    expect(result.current.loading).toBe(true);
  });

  test('has upload function', () => {
    const { result } = renderHook(() => useDocs('test-token'));
    
    expect(typeof result.current.upload).toBe('function');
  });

  test('has delete function', () => {
    const { result } = renderHook(() => useDocs('test-token'));
    
    expect(typeof result.current.remove).toBe('function');
  });
});
