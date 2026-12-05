import { Capacitor } from '@capacitor/core';
import apiClient from '../../services/api';
import PythonBackend from '../../plugins/PythonBackend';
import { downloadBackup } from '../../services/userApi';

jest.mock('@capacitor/core', () => ({
  Capacitor: {
    isNativePlatform: jest.fn(),
  },
}));

jest.mock('../../services/api', () => ({
  __esModule: true,
  default: {
    get: jest.fn(),
    post: jest.fn(),
    put: jest.fn(),
  },
}));

jest.mock('../../plugins/PythonBackend', () => ({
  __esModule: true,
  default: {
    saveFileToDownloads: jest.fn(),
  },
}));

describe('downloadBackup', () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  it('uses PythonBackend.saveFileToDownloads on Capacitor native Android', async () => {
    (Capacitor.isNativePlatform as jest.Mock).mockReturnValue(true);
    const jsonPayload = JSON.stringify({ metadata: { version: '1.2' }, data: {} });
    (apiClient.get as jest.Mock).mockResolvedValue({
      data: new Blob([jsonPayload], { type: 'application/json' }),
      headers: {
        'content-disposition': 'attachment; filename="arthsaarthi_backup.json"',
      },
    });
    (PythonBackend.saveFileToDownloads as jest.Mock).mockResolvedValue({
      success: true,
      location: 'Downloads/arthsaarthi_backup.json',
    });

    const location = await downloadBackup();

    expect(PythonBackend.saveFileToDownloads).toHaveBeenCalledWith({
      filename: 'arthsaarthi_backup.json',
      content: jsonPayload,
      mimeType: 'application/json',
    });
    expect(location).toBe('Downloads/arthsaarthi_backup.json');
  });

  it('uses browser anchor download on web', async () => {
    (Capacitor.isNativePlatform as jest.Mock).mockReturnValue(false);
    (apiClient.get as jest.Mock).mockResolvedValue({
      data: '{"ok":true}',
      headers: {},
    });

    const createObjectURL = jest.fn().mockReturnValue('blob:mock-url');
    const revokeObjectURL = jest.fn();
    window.URL.createObjectURL = createObjectURL;
    window.URL.revokeObjectURL = revokeObjectURL;

    const clickSpy = jest.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});

    const location = await downloadBackup();

    expect(PythonBackend.saveFileToDownloads).not.toHaveBeenCalled();
    expect(createObjectURL).toHaveBeenCalledTimes(1);
    expect(clickSpy).toHaveBeenCalledTimes(1);
    expect(revokeObjectURL).toHaveBeenCalledWith('blob:mock-url');
    expect(location).toBeUndefined();

    clickSpy.mockRestore();
  });
});
