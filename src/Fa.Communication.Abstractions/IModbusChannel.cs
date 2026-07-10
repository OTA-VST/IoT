using System;
using System.Threading;
using System.Threading.Tasks;

namespace Fa.Communication.Abstractions
{
    /// <summary>
    /// Modbus プロトコルの低レベル通信抽象（差し替えの継ぎ目）。
    /// NModbus 実装・自前実装のいずれもこの I/F の裏に隠す。
    /// 生のレジスタ/コイル配列のみを扱い、型変換・スケーリングは上位（アダプタ層）が行う。
    /// </summary>
    public interface IModbusChannel : IDisposable
    {
        bool IsConnected { get; }

        Task ConnectAsync(CancellationToken cancellationToken);

        Task DisconnectAsync();

        // --- 読取 ---
        Task<ushort[]> ReadHoldingRegistersAsync(byte unitId, ushort startAddress, ushort count, CancellationToken cancellationToken);

        Task<ushort[]> ReadInputRegistersAsync(byte unitId, ushort startAddress, ushort count, CancellationToken cancellationToken);

        Task<bool[]> ReadCoilsAsync(byte unitId, ushort startAddress, ushort count, CancellationToken cancellationToken);

        Task<bool[]> ReadDiscreteInputsAsync(byte unitId, ushort startAddress, ushort count, CancellationToken cancellationToken);

        // --- 書込 ---
        Task WriteHoldingRegistersAsync(byte unitId, ushort startAddress, ushort[] values, CancellationToken cancellationToken);

        Task WriteCoilsAsync(byte unitId, ushort startAddress, bool[] values, CancellationToken cancellationToken);
    }
}
