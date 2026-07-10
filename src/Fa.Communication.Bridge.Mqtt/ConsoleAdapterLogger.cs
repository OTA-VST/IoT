using System;
using Fa.Communication.Abstractions;

namespace Fa.Communication.Bridge.Mqtt
{
    /// <summary>標準出力へ書くだけの簡易ロガー（ブリッジ稼働状況の可視化用）。</summary>
    internal sealed class ConsoleAdapterLogger : IAdapterLogger
    {
        public void Log(AdapterLogLevel level, string message, Exception exception = null)
        {
            string line = $"{DateTime.Now:HH:mm:ss.fff} [{level,-7}] {message}";
            if (exception != null) line += $" :: {exception.GetType().Name}: {exception.Message}";
            Console.WriteLine(line);
        }
    }
}
