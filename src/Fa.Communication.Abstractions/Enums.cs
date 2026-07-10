namespace Fa.Communication.Abstractions
{
    /// <summary>Modbus のデータ領域種別。</summary>
    public enum ModbusObjectType
    {
        /// <summary>コイル。ビット、読書き。FC01/05/15。</summary>
        Coil,

        /// <summary>離散入力。ビット、読取専用。FC02。</summary>
        DiscreteInput,

        /// <summary>保持レジスタ。16bit、読書き。FC03/06/16。</summary>
        HoldingRegister,

        /// <summary>入力レジスタ。16bit、読取専用。FC04。</summary>
        InputRegister,
    }

    /// <summary>タグ値の論理データ型。レジスタ列をどう解釈するかを表す。</summary>
    public enum ModbusValueType
    {
        Bool,
        Int16,
        UInt16,
        Int32,
        UInt32,
        Float32,
        // 将来拡張: Int64, UInt64, Double, String
    }

    /// <summary>32bit以上の値を複数レジスタで表す際のワード順。</summary>
    public enum WordOrder
    {
        /// <summary>上位ワードが先（Modbus標準・ビッグエンディアン）。</summary>
        BigEndian,

        /// <summary>下位ワードが先（リトルエンディアン）。</summary>
        LittleEndian,
    }

    /// <summary>タグのアクセス種別。</summary>
    public enum TagAccess
    {
        ReadOnly,
        ReadWrite,
    }

    /// <summary>タグ値の品質。</summary>
    public enum TagQuality
    {
        Good,
        Uncertain,
        Bad,
        CommunicationError,
    }

    /// <summary>アダプタの接続状態。</summary>
    public enum ConnectionState
    {
        Disconnected,
        Connecting,
        Connected,
        Faulted,
    }
}
