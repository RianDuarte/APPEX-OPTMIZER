"""
Driver installation support - AI performance analysis and install buttons.
"""
import re
import os
import urllib.request
import subprocess
from PySide6.QtCore import QThread, Signal as pyqtSignal


# Performance driver database - direct download URLs
PERF_DRIVER_DB = {
    'gpu': {
        'nvidia': [
            (r'RTX 4\d{2}', '551.86', 'Game Ready', 'https://us.download.nvidia.com/Windows/551.86/551.86-desktop-win10-win11-64bit-international-dch-whql.exe'),
            (r'RTX 3\d{2}', '551.86', 'Game Ready', 'https://us.download.nvidia.com/Windows/551.86/551.86-desktop-win10-win11-64bit-international-dch-whql.exe'),
            (r'RTX 2\d{3}', '472.12', 'Studio', 'https://us.download.nvidia.com/Windows/472.12/472.12-desktop-win10-win11-64bit-international-nsd-whql.exe'),
            (r'GTX 16\d{2}', '472.12', 'Studio', 'https://us.download.nvidia.com/Windows/472.12/472.12-desktop-win10-win11-64bit-international-nsd-whql.exe'),
        ],
        'amd': [
            (r'Radeon RX 7\d{3}', '24.3.1', 'Adrenalin', 'https://drivers.amd.com/drivers/whql-amd-software-adrenalin-edition-24.3.1-win10-win11-64bit.exe'),
            (r'Radeon RX 6\d{3}', '24.3.1', 'Adrenalin', 'https://drivers.amd.com/drivers/whql-amd-software-adrenalin-edition-24.3.1-win10-win11-64bit.exe'),
        ],
    },
    'chipset': {
        'intel': [('.*', '10.1.19627.8427', 'Chipset Driver', 'https://downloadmirror.intel.com/29999/eng/infinst_autol.exe')],
        'amd': [('.*', '6.07.22.037', 'Chipset Driver', 'https://drivers.amd.com/drivers/amd-chipset-drivers-6.07.22.037.exe')],
    },
    'network': {
        'intel': [('.*', '23.110.0', 'Network Driver', 'https://downloadmirror.intel.com/30231/eng/WiFi-23.110.0-Driver64-Win10-Win11.exe')],
        'realtek': [('.*', '10.50', 'Network Driver', 'https://www.realtek.com/Download/GetDownload?fid=1239')],
    },
    'audio': {
        'realtek': [('.*', '6.0.9689', 'Audio Driver', 'https://www.realtek.com/Download/GetDownload?fid=1240')],
        'intel': [('.*', '10.30.00.10667', 'Audio Driver', 'https://downloadmirror.intel.com/30232/eng/WiFi-23.110.0-Driver64-Win10-Win11.exe')],
        'nvidia': [('.*', '1.0.0.98', 'HD Audio', 'https://us.download.nvidia.com/Windows/551.86/551.86-hd-audio-win10-win11-64bit-international.exe')],
    },
    'storage': {
        'intel': [
            (r'Intel.*SSD.*', '19.5.2.1057', 'Intel RST Driver', 'https://downloadmirror.intel.com/750709/SetupRST.exe'),
            (r'Intel.*Optane.*', '19.5.2.1057', 'Intel Optane Driver', 'https://downloadmirror.intel.com/750709/SetupRST.exe'),
            ('.*', '19.5.2.1057', 'Intel RST Driver', 'https://downloadmirror.intel.com/750709/SetupRST.exe'),
        ],
        'samsung': [
            (r'Samsung.*980.*PRO', '3.3.1.2003', 'Samsung NVMe Driver', 'https://download.semiconductor.samsung.com/resources/software-resources/Samsung_NVM_Express_Driver_3.3.1.2003.zip'),
            (r'Samsung.*970.*', '3.3.1.2003', 'Samsung NVMe Driver', 'https://download.semiconductor.samsung.com/resources/software-resources/Samsung_NVM_Express_Driver_3.3.1.2003.zip'),
            (r'Samsung.*960.*', '3.3.1.2003', 'Samsung NVMe Driver', 'https://download.semiconductor.samsung.com/resources/software-resources/Samsung_NVM_Express_Driver_3.3.1.2003.zip'),
            ('.*', '3.3.1.2003', 'Samsung NVMe Driver', 'https://download.semiconductor.samsung.com/resources/software-resources/Samsung_NVM_Express_Driver_3.3.1.2003.zip'),
        ],
        'wd': [
            (r'WD.*Black.*SN850X', '1.0.0.1019', 'WD Black NVMe Driver', 'https://downloads.westerndigital.com/downloads/WD_Black_SN850X_NVMe_SSD_Driver_1.0.0.1019.zip'),
            (r'WD.*Black.*SN850', '1.0.0.1019', 'WD Black NVMe Driver', 'https://downloads.westerndigital.com/downloads/WD_Black_SN850X_NVMe_SSD_Driver_1.0.0.1019.zip'),
            (r'WD.*Blue.*SN570', '1.0.0.1019', 'WD Blue NVMe Driver', 'https://downloads.westerndigital.com/downloads/WD_Black_SN850X_NVMe_SSD_Driver_1.0.0.1019.zip'),
            ('.*', '1.0.0.1019', 'WD NVMe Driver', 'https://downloads.westerndigital.com/downloads/WD_Black_SN850X_NVMe_SSD_Driver_1.0.0.1019.zip'),
        ],
        'standard': [
            (r'Standard.*NVM.*Express.*Controller', '1.0.0.1011', 'Microsoft Standard NVMe Driver', 'https://download.microsoft.com/download/8/9/7/897f79f8-0e3c-42d8-8e42-12b7b69e7c7b/StandardNVMExpressController.zip'),
            (r'Standard.*NVMe.*Controller', '1.0.0.1011', 'Microsoft Standard NVMe Driver', 'https://download.microsoft.com/download/8/9/7/897f79f8-0e3c-42d8-8e42-12b7b69e7c7b/StandardNVMExpressController.zip'),
            (r'NVM.*Express.*Controller', '1.0.0.1011', 'Microsoft Standard NVMe Driver', 'https://download.microsoft.com/download/8/9/7/897f79f8-0e3c-42d8-8e42-12b7b69e7c7b/StandardNVMExpressController.zip'),
            (r'NVMe.*Controller', '1.0.0.1011', 'Microsoft Standard NVMe Driver', 'https://download.microsoft.com/download/8/9/7/897f79f8-0e3c-42d8-8e42-12b7b69e7c7b/StandardNVMExpressController.zip'),
        ],
        'micron': [
            (r'Micron.*2300.*', '1.0.0.1019', 'Micron NVMe Driver', 'https://www.micron.com/~/media/documents/products/ssd/client-ssd/software/micron-nvme-ssd-driver.zip'),
            (r'Micron.*2200.*', '1.0.0.1019', 'Micron NVMe Driver', 'https://www.micron.com/~/media/documents/products/ssd/client-ssd/software/micron-nvme-ssd-driver.zip'),
            ('.*', '1.0.0.1019', 'Micron NVMe Driver', 'https://www.micron.com/~/media/documents/products/ssd/client-ssd/software/micron-nvme-ssd-driver.zip'),
        ],
        'crucial': [
            (r'Crucial.*P5.*Plus', '1.0.0.1019', 'Crucial NVMe Driver', 'https://www.crucial.com/support/ssd-support'),
            (r'Crucial.*P5.*', '1.0.0.1019', 'Crucial NVMe Driver', 'https://www.crucial.com/support/ssd-support'),
            (r'Crucial.*P3.*', '1.0.0.1019', 'Crucial NVMe Driver', 'https://www.crucial.com/support/ssd-support'),
            ('.*', '1.0.0.1019', 'Crucial NVMe Driver', 'https://www.crucial.com/support/ssd-support'),
        ],
        'sk_hynix': [
            (r'SK.*hynix.*Platinum.*P41', '1.0.0.1019', 'SK hynix NVMe Driver', 'https://www.skhynix.com/'),
            (r'SK.*hynix.*Gold.*P31', '1.0.0.1019', 'SK hynix NVMe Driver', 'https://www.skhynix.com/'),
            ('.*', '1.0.0.1019', 'SK hynix NVMe Driver', 'https://www.skhynix.com/'),
        ],
        'kingston': [
            (r'Kingston.*KC3000', '1.0.0.1019', 'Kingston NVMe Driver', 'https://www.kingston.com/'),
            (r'Kingston.*KC2500', '1.0.0.1019', 'Kingston NVMe Driver', 'https://www.kingston.com/'),
            ('.*', '1.0.0.1019', 'Kingston NVMe Driver', 'https://www.kingston.com/'),
        ],
    },
    'usb': {
        'intel': [('.*', '10.0.22621.1', 'USB Driver', 'https://downloadmirror.intel.com/30233/eng/USB-10.0.22621.1-Driver64-Win10-Win11.exe')],
        'amd': [('.*', '1.1.0.401', 'USB Driver', 'https://drivers.amd.com/drivers/amd-usb-3.0-host-controller-driver-1.1.0.401.exe')],
    },
}


def find_best_perf_driver(category, device_name, manufacturer):
    """Find best performance driver for given hardware."""
    cat_map = {
        'GPU': 'gpu', 'CHIPSET': 'chipset', 'REDE': 'network',
        'AUDIO': 'audio', 'ARMAZENAMENTO': 'storage', 'USB': 'usb'
    }
    cat_key = cat_map.get(category.upper() if isinstance(category, str) else '', None)
    if not cat_key:
        return None

    mfg_lower = (manufacturer or '').lower()
    name_lower = (device_name or '').lower()

    # Map manufacturer to our database keys
    if 'nvidia' in mfg_lower or 'nvidia' in name_lower:
        mfg_key = 'nvidia'
    elif 'amd' in mfg_lower or 'radeon' in name_lower or 'ati' in name_lower:
        mfg_key = 'amd'
    elif 'intel' in mfg_lower:
        mfg_key = 'intel'
    elif 'realtek' in mfg_lower or 'realtek' in name_lower:
        mfg_key = 'realtek'
    elif 'killer' in mfg_lower or 'killer' in name_lower:
        mfg_key = 'killer'
    elif 'samsung' in mfg_lower or 'samsung' in name_lower:
        mfg_key = 'samsung'
    elif 'wd' in mfg_lower or 'western digital' in name_lower:
        mfg_key = 'wd'
    elif 'micron' in mfg_lower or 'micron' in name_lower:
        mfg_key = 'micron'
    elif 'crucial' in mfg_lower or 'crucial' in name_lower:
        mfg_key = 'crucial'
    elif 'sk hynix' in mfg_lower or 'skhynix' in name_lower:
        mfg_key = 'sk_hynix'
    elif 'kingston' in mfg_lower or 'kingston' in name_lower:
        mfg_key = 'kingston'
    elif cat_key == 'storage' and ('standard' in name_lower or 'nvme' in name_lower):
        mfg_key = 'standard'
    else:
        return None

    cat_db = PERF_DRIVER_DB.get(cat_key, {})
    entries = cat_db.get(mfg_key, [])

    # Try exact match first
    for pattern, vers, dtype, url in entries:
        if re.search(pattern, device_name or '', re.IGNORECASE):
            return {'version': vers, 'type': dtype, 'url': url}

    # Try generic match
    for pattern, vers, dtype, url in entries:
        if pattern == '.*':
            return {'version': vers, 'type': dtype, 'url': url}

    # Try other manufacturers in same category (fallback)
    for mfg, mfg_entries in cat_db.items():
        for pattern, vers, dtype, url in mfg_entries:
            if pattern == '.*':
                return {'version': vers, 'type': dtype, 'url': url}

    # Try other manufacturers in same category (fallback)
    for mfg, mfg_entries in cat_db.items():
        for pattern, vers, dtype, url in mfg_entries:
            if pattern == '.*':
                return {'version': vers, 'type': dtype, 'url': url}

    return None


class DriverInstallWorker(QThread):
    """Thread for downloading and silently installing drivers."""
    progress = pyqtSignal(int)
    status = pyqtSignal(str)
    finished = pyqtSignal(bool, str)

    def __init__(self, driver_info: dict, parent=None):
        super().__init__(parent)
        self._info = driver_info
        self._url = driver_info.get('download_url', '')
        self._canceled = False
        self._running = True

    def stop(self):
        """Stop the worker thread safely."""
        self._canceled = True
        self._running = False
        self.requestInterruption()
        if self.isRunning():
            self.quit()
            if not self.wait(2000):
                self.terminate()
                self.wait(500)

    def run(self):
        if not self._url or not self._running:
            self.status.emit("URL de download não disponível")
            self.finished.emit(False, "URL não disponível")
            return

        device_name = self._info.get('device_name', 'driver')
        safe_name = re.sub(r'[^a-zA-Z0-9]', '_', device_name)[:30]
        temp_dir = os.environ.get('TEMP', 'C:\\Windows\\Temp')
        installer_path = os.path.join(temp_dir, f"{safe_name}.exe")

        self.status.emit("Baixando driver...")
        try:
            def _report(block_num, block_size, total_size):
                if self._canceled:
                    raise Exception("Cancelado")
                if total_size > 0:
                    pct = min(100, int((block_num * block_size * 100) / total_size))
                    self.progress.emit(pct)

            # Use custom opener to suppress output
            opener = urllib.request.build_opener()
            opener.addheaders = [('User-Agent', 'Mozilla/5.0')]
            urllib.request.install_opener(opener)
            urllib.request.urlretrieve(self._url, installer_path, _report)
        except Exception as e:
            self.status.emit(f"Erro no download: {e}")
            self.finished.emit(False, f"Falha no download: {e}")
            return

        if not os.path.exists(installer_path):
            self.finished.emit(False, "Arquivo não encontrado")
            return

        self.status.emit("Instalando driver...")
        try:
            # Try multiple silent installation methods
            silent_flags = [
                ['/S', '/quiet', '/norestart'],
                ['/S', '/silent', '/norestart'],
                ['/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART'],
                ['-s', '-q', '-norestart']
            ]

            success = False
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = subprocess.SW_HIDE

            for flags in silent_flags:
                result = subprocess.run(
                    [installer_path] + flags,
                    capture_output=True, text=True, timeout=600,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    startupinfo=startupinfo
                )
                if result.returncode == 0:
                    success = True
                    break

            if not success:
                # Fallback to basic execution if silent flags fail
                result = subprocess.run(
                    [installer_path],
                    capture_output=True, text=True, timeout=600,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    startupinfo=startupinfo
                )
                success = result.returncode == 0
        except Exception as e:
            self.status.emit(f"Erro na instalação: {e}")
            success = False

        try:
            if os.path.exists(installer_path):
                os.remove(installer_path)
        except:
            pass

        if success:
            self.finished.emit(True, "Instalação concluída")
        else:
            self.finished.emit(False, "Falha na instalação")
