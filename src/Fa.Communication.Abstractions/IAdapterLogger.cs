using System;

namespace Fa.Communication.Abstractions
{
    public enum AdapterLogLevel
    {
        Debug,
        Info,
        Warning,
        Error,
    }

    /// <summary>
    /// ロギング抽象。特定のログ基盤(DI)を強制しないための最小 I/F。
    /// One.sln 側で任意実装を注入できる。未指定時は <see cref="NullAdapterLogger"/> を使う。
    /// </summary>
    public interface IAdapterLogger
    {
        void Log(AdapterLogLevel level, string message, Exception exception = null);
    }

    /// <summary>何もしないロガー（既定）。</summary>
    public sealed class NullAdapterLogger : IAdapterLogger
    {
        public static readonly NullAdapterLogger Instance = new NullAdapterLogger();

        private NullAdapterLogger() { }

        public void Log(AdapterLogLevel level, string message, Exception exception = null)
        {
            // no-op
        }
    }
}
