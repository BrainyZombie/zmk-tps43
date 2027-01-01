import CoreBluetooth
import Foundation

// Share Darwin's mach_absolute_time clock with Python's time.monotonic_ns().
private let scale: mach_timebase_info_data_t = {
  var t = mach_timebase_info_data_t()
  mach_timebase_info(&t)
  return t
}()
func macTime() -> UInt64 {
  let ticks = mach_absolute_time()
  let d = UInt64(scale.denom)
  let n = UInt64(scale.numer)
  return (ticks / d) * n + (ticks % d) * n / d
}

final class Radio: NSObject, CBCentralManagerDelegate, CBPeripheralDelegate {
  let service = CBUUID(string: "43EC0400-44AA-49B8-ACE1-4447EC325BB1")
  let stream = CBUUID(string: "43EC0401-44AA-49B8-ACE1-4447EC325BB1")
  let queue = DispatchQueue(label: "local.corne.tps43ble.rx", qos: .userInteractive)
  var central: CBCentralManager?
  var peer: CBPeripheral?
  var target = ""
  var secret = Data()
  var send: (([String: Any]) -> Void)?
  func status(_ s: String) { print("BLE",s); fflush(stdout); send?(["link": s, "target": target]) }
  func set(_ name: String, key: Data) {
    queue.async {
      self.target = name
      self.secret = key
      if let p = self.peer { self.central?.cancelPeripheralConnection(p) }
      self.central?.stopScan()
      if name.isEmpty { return }
      if self.central == nil {
        self.central = CBCentralManager(delegate: self, queue: self.queue)
      } else {
        self.scan()
      }
    }
  }
  func scan() {
    guard !target.isEmpty, peer == nil else { return }
    guard central?.state == .poweredOn else {
      status("Bluetooth unavailable or denied")
      return
    }
    status("Scanning for " + target)
    central?.scanForPeripherals(
      withServices: [service], options: [CBCentralManagerScanOptionAllowDuplicatesKey: true])
  }
  func centralManagerDidUpdateState(_ central: CBCentralManager) {
    if central.state != .poweredOn { peer = nil }
    scan()
  }
  func centralManager(
    _ central: CBCentralManager, didDiscover p: CBPeripheral, advertisementData ad: [String: Any],
    rssi: NSNumber
  ) {
    guard peer == nil, !target.isEmpty, ad[CBAdvertisementDataLocalNameKey] as? String == target
    else { return }
    peer = p
    p.delegate = self
    central.stopScan()
    status("Connecting")
    central.connect(p)
  }
  func centralManager(_ central: CBCentralManager, didConnect p: CBPeripheral) {
    guard peer === p, !target.isEmpty else {
      central.cancelPeripheralConnection(p)
      return
    }
    p.discoverServices([service])
  }
  func failed(_ p: CBPeripheral) {
    guard peer === p else { return }
    status("BLE disconnected")
    peer = nil
    queue.asyncAfter(deadline: .now() + 0.6) { self.scan() }
  }
  func centralManager(_ c: CBCentralManager, didFailToConnect p: CBPeripheral, error: Error?) {
    failed(p)
  }
  func centralManager(_ c: CBCentralManager, didDisconnectPeripheral p: CBPeripheral, error: Error?)
  { failed(p) }
  func peripheral(_ p: CBPeripheral, didDiscoverServices error: Error?) {
    guard peer === p, let s = p.services?.first(where: { $0.uuid == service }) else {
      central?.cancelPeripheralConnection(p)
      return
    }
    p.discoverCharacteristics([stream], for: s)
  }
  func peripheral(_ p: CBPeripheral, didDiscoverCharacteristicsFor s: CBService, error: Error?) {
    guard peer === p, let c = s.characteristics?.first(where: { $0.uuid == stream }),
      c.properties.contains([.notify, .write]), secret.count == 16
    else {
      central?.cancelPeripheralConnection(p)
      return
    }
    status("Securing link")
    p.writeValue(secret, for: c, type: .withResponse)
  }
  func peripheral(_ p: CBPeripheral, didWriteValueFor c: CBCharacteristic, error: Error?) {
    guard p === peer, error == nil, c.uuid == stream else {
      status("BLE authorization failed")
      return
    }
    p.setNotifyValue(true, for: c)
  }
  func peripheral(
    _ p: CBPeripheral, didUpdateNotificationStateFor c: CBCharacteristic, error: Error?
  ) {
    status(c.isNotifying ? "Subscribed · lift fingers" : "Subscription failed")
  }
  func peripheral(_ p: CBPeripheral, didUpdateValueFor c: CBCharacteristic, error: Error?) {
    let ns = macTime()
    guard peer === p, c.uuid == stream, let data = c.value, error == nil, !target.isEmpty else {
      return
    }
    send?(["ble": data.base64EncodedString(), "ns": ns, "target": target])
  }
}
