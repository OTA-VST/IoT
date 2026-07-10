using System;
using System.IO;
using System.Text.Json;
using System.Text.Json.Serialization;
using Fa.Communication.Abstractions;

namespace Fa.Communication.Configuration
{
    /// <summary>設定ファイル(JSON)から <see cref="DeviceConfig"/> を読み込む。</summary>
    public static class DeviceConfigLoader
    {
        private static readonly JsonSerializerOptions Options = CreateOptions();

        private static JsonSerializerOptions CreateOptions()
        {
            var o = new JsonSerializerOptions
            {
                PropertyNameCaseInsensitive = true,
                ReadCommentHandling = JsonCommentHandling.Skip,
                AllowTrailingCommas = true,
            };
            // 列挙は "HoldingRegister" のような文字列で記述できるようにする。
            o.Converters.Add(new JsonStringEnumConverter());
            return o;
        }

        /// <summary>ファイルパスから読み込む。</summary>
        public static DeviceConfig Load(string path)
        {
            if (path == null) throw new ArgumentNullException(nameof(path));
            if (!File.Exists(path))
                throw new FileNotFoundException($"設定ファイルが見つかりません: {path}", path);
            return FromJson(File.ReadAllText(path));
        }

        /// <summary>JSON 文字列から読み込む。</summary>
        public static DeviceConfig FromJson(string json)
        {
            if (json == null) throw new ArgumentNullException(nameof(json));

            DeviceConfigDto dto;
            try
            {
                dto = JsonSerializer.Deserialize<DeviceConfigDto>(json, Options);
            }
            catch (JsonException ex)
            {
                throw new FormatException($"設定 JSON の解析に失敗しました: {ex.Message}", ex);
            }

            if (dto == null)
                throw new FormatException("設定 JSON が空です。");

            return ToConfig(dto);
        }

        private static DeviceConfig ToConfig(DeviceConfigDto dto)
        {
            var config = new DeviceConfig
            {
                Host = dto.Host,
                Port = dto.Port,
                UnitId = dto.UnitId,
                PollInterval = TimeSpan.FromMilliseconds(dto.PollIntervalMs),
                Timeout = TimeSpan.FromMilliseconds(dto.TimeoutMs),
                RetryCount = dto.RetryCount,
            };

            if (dto.Tags != null)
            {
                foreach (var t in dto.Tags)
                {
                    if (string.IsNullOrWhiteSpace(t.TagId))
                        throw new FormatException("TagId が空のタグ定義があります。");

                    config.Tags.Add(new TagDefinition
                    {
                        TagId = t.TagId,
                        ObjectType = t.ObjectType,
                        Address = t.Address,
                        ValueType = t.ValueType,
                        WordOrder = t.WordOrder,
                        Scale = t.Scale,
                        Offset = t.Offset,
                        Access = t.Access,
                        Deadband = t.Deadband,
                    });
                }
            }

            return config;
        }
    }
}
