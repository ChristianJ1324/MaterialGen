Shader "UniversalMaterialImporter/Emissive (URP)"
{
    Properties
    {
        _Color ("Color", Color) = (1, 0.2, 0.05, 1)
        _Intensity ("Intensity", Float) = 10
        _PulseSpeed ("Pulse Speed", Float) = 3
        _PulseMin ("Pulse Min", Float) = 0.35
        _FlickerSpeed ("Flicker Speed", Float) = 14
        _FlickerAmount ("Flicker Amount", Float) = 0.35
        _NoiseScale ("Noise Scale", Float) = 5
        _NoiseStrength ("Noise Strength", Float) = 0.35
        _PannerSpeed ("Panner Speed", Vector) = (0.05, 0.03, 0, 0)
        _RimColor ("Rim Color", Color) = (1, 1, 1, 1)
        _RimIntensity ("Rim Intensity", Float) = 2
        _FresnelExponent ("Fresnel Exponent", Float) = 3
    }
    SubShader
    {
        Tags { "RenderType" = "Opaque" "Queue" = "Geometry" "RenderPipeline" = "UniversalPipeline" }
        Pass
        {
            Name "Unlit"
            Tags { "LightMode" = "UniversalForward" }
            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"

            CBUFFER_START(UnityPerMaterial)
                float4 _Color;
                float4 _RimColor;
                float _Intensity;
                float _PulseSpeed;
                float _PulseMin;
                float _FlickerSpeed;
                float _FlickerAmount;
                float _NoiseScale;
                float _NoiseStrength;
                float _RimIntensity;
                float _FresnelExponent;
                float4 _PannerSpeed;
            CBUFFER_END

            struct Attributes
            {
                float4 positionOS : POSITION;
                float3 normalOS : NORMAL;
                float2 uv : TEXCOORD0;
            };

            struct Varyings
            {
                float4 positionCS : SV_POSITION;
                float2 uv : TEXCOORD0;
                float3 normalWS : TEXCOORD1;
                float3 viewDirWS : TEXCOORD2;
            };

            Varyings vert(Attributes IN)
            {
                Varyings OUT;
                VertexPositionInputs pos = GetVertexPositionInputs(IN.positionOS.xyz);
                OUT.positionCS = pos.positionCS;
                OUT.uv = IN.uv;
                OUT.normalWS = TransformObjectToWorldNormal(IN.normalOS);
                OUT.viewDirWS = GetWorldSpaceViewDir(pos.positionWS);
                return OUT;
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

            half4 frag(Varyings IN) : SV_Target
            {
                float t = _Time.y;
                float wave = 0.5 + 0.5 * sin(t * _PulseSpeed);
                float fl = 0.5 + 0.5 * sin(t * _FlickerSpeed + sin(t * _FlickerSpeed * 0.37) * 2.3);
                float flick = lerp(1.0, fl, saturate(_FlickerAmount));
                float pulse = saturate(lerp(_PulseMin, 1.0, wave) * flick);
                float2 uv = IN.uv + _PannerSpeed.xy * t;
                float n = fbm(uv * _NoiseScale);
                float mask = lerp(1.0, n, saturate(_NoiseStrength));
                float fres = pow(1.0 - saturate(dot(normalize(IN.normalWS), normalize(IN.viewDirWS))), max(_FresnelExponent, 0.001));
                float3 core = _Color.rgb * _Intensity * pulse * mask;
                float3 rim = _RimColor.rgb * _RimIntensity * fres;
                return half4(core + rim, 1.0);
            }
            ENDHLSL
        }
    }
    Fallback Off
}
