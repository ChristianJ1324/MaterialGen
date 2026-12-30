Shader "UniversalMaterialImporter/Galaxy (Built-in)"
{
    Properties
    {
        _ColorA ("Color A", Color) = (0.1, 0.02, 0.3, 1)
        _ColorB ("Color B", Color) = (0, 0.6, 1, 1)
        _Intensity ("Intensity", Float) = 4
        _StarIntensity ("Star Intensity", Float) = 1.5
        _ParallaxDepth ("Parallax Depth", Float) = 0.06
        _NebulaScale ("Nebula Scale", Float) = 3
        _StarScale ("Star Scale", Float) = 24
        _StarDensity ("Star Density", Float) = 0.85
        _TwinkleSpeed ("Twinkle Speed", Float) = 2
        _PanSpeed ("Pan Speed", Vector) = (0.02, 0.01, 0, 0)
    }
    SubShader
    {
        Tags { "RenderType" = "Opaque" "Queue" = "Geometry" }
        Cull Off
        Pass
        {
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma target 3.0
            #include "UnityCG.cginc"

            fixed4 _ColorA;
            fixed4 _ColorB;
            float _Intensity;
            float _StarIntensity;
            float _ParallaxDepth;
            float _NebulaScale;
            float _StarScale;
            float _StarDensity;
            float _TwinkleSpeed;
            float4 _PanSpeed;

            struct appdata
            {
                float4 vertex : POSITION;
                float3 normal : NORMAL;
                float2 uv : TEXCOORD0;
            };

            struct v2f
            {
                float4 pos : SV_POSITION;
                float2 uv : TEXCOORD0;
                float3 viewDirWS : TEXCOORD1;
            };

            v2f vert(appdata v)
            {
                v2f o;
                o.pos = UnityObjectToClipPos(v.vertex);
                o.uv = v.uv;
                float3 worldPos = mul(unity_ObjectToWorld, v.vertex).xyz;
                o.viewDirWS = _WorldSpaceCameraPos - worldPos;
                return o;
            }

            float hash21(float2 p)
            {
                return frac(sin(dot(p, float2(127.1, 311.7))) * 43758.5453);
            }

            float valueNoise(float2 p)
            {
                float2 i = floor(p);
                float2 f = frac(p);
                f = f * f * (3.0 - 2.0 * f);
                float a = hash21(i);
                float b = hash21(i + float2(1.0, 0.0));
                float c = hash21(i + float2(0.0, 1.0));
                float d = hash21(i + float2(1.0, 1.0));
                return lerp(lerp(a, b, f.x), lerp(c, d, f.x), f.y);
            }

            float fbm(float2 p)
            {
                float v = 0.0;
                float amp = 0.5;
                for (int i = 0; i < 4; i++)
                {
                    v += amp * valueNoise(p);
                    p *= 2.03;
                    amp *= 0.5;
                }
                return v;
            }

            float starField(float2 uv, float scale, float density)
            {
                float2 p = uv * scale;
                float2 ip = floor(p);
                float2 fp = frac(p) - 0.5;
                float h = hash21(ip);
                float2 off = float2(frac(h * 17.13), frac(h * 29.71)) - 0.5;
                float d = length(fp - off * 0.6);
                float star = (1.0 - smoothstep(0.0, 0.17, d)) * step(density, h);
                float tw = 0.65 + 0.35 * sin(_Time.y * _TwinkleSpeed * (0.6 + h * 2.4) + h * 43.0);
                return star * tw;
            }

            fixed4 frag(v2f i) : SV_Target
            {
                float2 uv = i.uv + _PanSpeed.xy * _Time.y;
                float2 viewShift = normalize(i.viewDirWS).xy * _ParallaxDepth * 0.25;
                float n1 = fbm((uv + viewShift) * _NebulaScale);
                float n2 = fbm((uv * 2.3 + 4.7 - viewShift * 0.6) * _NebulaScale);
                float mask = pow(saturate(n1 * n2 * 1.6), 1.4);
                float mixv = saturate(0.5 + 0.5 * sin(uv.x * 2.7 + uv.y * 3.3 + n1 * 3.2));
                float3 neb = lerp(_ColorA.rgb, _ColorB.rgb, mixv) * mask * _Intensity;
                float3 st = starField(uv + viewShift * 0.5, _StarScale, _StarDensity) * float3(0.85, 0.92, 1.0);
                st += starField(uv * 1.83 + float2(17.0, 9.0), _StarScale, _StarDensity * 0.97) * float3(1.0, 0.9, 0.8) * 0.6;
                return fixed4(neb + st * _StarIntensity, 1.0);
            }
            ENDCG
        }
    }
    Fallback Off
}
