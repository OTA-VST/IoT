using System;

namespace Fa.Communication.Abstractions
{
    /// <summary>タグ値が更新されたときのイベント引数。</summary>
    public sealed class TagValueChangedEventArgs : EventArgs
    {
        public TagValueChangedEventArgs(TagValue value)
        {
            Value = value ?? throw new ArgumentNullException(nameof(value));
        }

        public TagValue Value { get; }
    }

    /// <summary>接続状態が変化したときのイベント引数。</summary>
    public sealed class ConnectionStateChangedEventArgs : EventArgs
    {
        public ConnectionStateChangedEventArgs(ConnectionState state)
        {
            State = state;
        }

        public ConnectionState State { get; }
    }
}
