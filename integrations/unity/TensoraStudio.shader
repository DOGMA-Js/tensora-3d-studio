Shader "TENSORA/Studio Look"
{
    Properties
    {
        [MainTexture] _Photo ("Source texture", 2D) = "white" {}
        [MainColor] _Tint ("Base color", Color) = (1,1,1,1)
        _ShadowRelief ("Shadow relief", Range(0,1)) = 0
        [HideInInspector] _Palette ("Photo RGB vertex palette", Float) = 0
        [HideInInspector] _Eye ("Eye", Float) = 0
        [HideInInspector] _Cornea ("Cornea", Float) = 0
        [HideInInspector] _Src ("Source blend", Float) = 1
        [HideInInspector] _Dst ("Destination blend", Float) = 0
        [HideInInspector] _Write ("Write depth", Float) = 1
        [HideInInspector] _Cull ("Cull mode", Float) = 0
    }

    CGINCLUDE
    #include "UnityCG.cginc"
    sampler2D _Photo;
    float4 _Photo_ST, _Tint;
    float _ShadowRelief, _Palette, _Eye, _Cornea;
    struct InputVertex {
        float4 position : POSITION;
        float3 normal : NORMAL;
        float2 uv : TEXCOORD0;
        float4 color : COLOR;
    };
    struct FragmentInput {
        float4 position : SV_POSITION;
        float3 normal : TEXCOORD0;
        float2 uv : TEXCOORD1;
        float3 tint : TEXCOORD2;
    };
    float3 photoLinear(float3 x) {
        return lerp(x/12.92, pow(max((x+.055)/1.055,0.),2.4), step(.040451,x));
    }
    FragmentInput studioVertex(InputVertex v) {
        FragmentInput o;
        o.position = UnityObjectToClipPos(v.position);
        o.normal = mul((float3x3)UNITY_MATRIX_IT_MV,v.normal);
        o.uv = TRANSFORM_TEX(v.uv,_Photo);
        o.tint = _Tint.rgb;
        #ifdef UNITY_COLORSPACE_GAMMA
            o.tint = photoLinear(o.tint);
        #endif
        if (_Palette > .5) o.tint = photoLinear(o.tint*v.color.rgb);
        return o;
    }
    float panel(float x, float softness) {
        return (x + sqrt(x*x + softness)) * .5;
    }
    float4 displayColor(float3 c, float alpha) {
        #ifdef UNITY_COLORSPACE_GAMMA
            c = LinearToGammaSpace(c);
        #endif
        return float4(c,alpha);
    }
    float4 studioFragment(FragmentInput i, float facing : VFACE) : SV_Target {
        float3 N = normalize(i.normal)*(facing >= 0. ? 1. : -1.);
        if (_Cornea > .5) {
            float3 d = reflect(float3(0.,0.,-1.),N);
            float key = pow(saturate(dot(d,normalize(float3(-.69,.82,.83)))),109.);
            float strip = pow(saturate(dot(d,normalize(float3(.93,.41,.37)))),248.);
            float edge = pow(1.-saturate(N.z),4.);
            return displayColor(float3(.92,.96,1.),saturate(.024+.13*edge+.75*key+.29*strip));
        }
        float3 photo = tex2D(_Photo,i.uv).rgb;
        #ifdef UNITY_COLORSPACE_GAMMA
            photo = photoLinear(photo);
        #endif
        float3 pigment = i.tint * photo;
        float3 L = normalize(float3(-.66,.63,.69));
        float3 B = normalize(float3(.76,.04,.64));
        float3 R = normalize(float3(.70,.55,-.63));
        float3 H = normalize(L + float3(0.,0.,1.));
        float rim = pow(1.-saturate(N.z),3.);
        // finish.js photographic branch with zero occlusion. GLB omits ambientField.
        float3 light = lerp(float3(.092,.075,.065),float3(.181,.194,.212),N.y*.5+.5);
        light += float3(.126,.148,.19) * panel(dot(N,B),.13);
        light += float3(.051,.041,.034) * max(-N.y,0.);
        light += float3(.99,.945,.88) * panel(dot(N,L),.053);
        light += float3(.83,.90,1.) * panel(dot(N,R),.027) * (.46+.42*rim);
        light += float3(.98,.95,.92) * (.068*rim);
        float ndh = saturate(dot(N,H));
        float sheen = .067*pow(ndh,13.) + .026*pow(ndh,42.);
        float relief = saturate(_ShadowRelief);
        float3 c = pigment * lerp(light*1.25,float3(1.,1.,1.),relief);
        c += float3(1.,.99,.96)*sheen*.28;
        c += _Eye*.45*float3(.51,.55,.59)*pow(ndh,420.);
        float3 excess = max(c-.77,0.);
        c = min(c,.77)+excess/(1.+excess*4.34);
        return displayColor(lerp(c,pigment,smoothstep(.53,1.,relief)),1.);
    }
    float4 studioDepth(FragmentInput i) : SV_Target {
        clip(.5 - _Cornea);
        return 0.;
    }
    ENDCG

    SubShader
    {
        Tags { "RenderPipeline"="UniversalPipeline" "RenderType"="Opaque" }
        Cull [_Cull]
        Pass
        {
            Tags { "LightMode"="DepthOnly" }
            ZWrite On ColorMask 0
            CGPROGRAM
            #pragma target 3.5
            #pragma vertex studioVertex
            #pragma fragment studioDepth
            ENDCG
        }
        Pass
        {
            Tags { "LightMode"="SRPDefaultUnlit" }
            Blend [_Src] [_Dst]
            ZWrite [_Write]
            CGPROGRAM
            #pragma target 3.5
            #pragma vertex studioVertex
            #pragma fragment studioFragment
            ENDCG
        }
    }

    SubShader
    {
        Tags { "RenderPipeline"="HDRenderPipeline" "RenderType"="Opaque" }
        Cull [_Cull]
        Pass
        {
            Tags { "LightMode"="DepthForwardOnly" }
            ZWrite On ColorMask 0
            CGPROGRAM
            #pragma target 4.5
            #pragma vertex studioVertex
            #pragma fragment studioDepth
            ENDCG
        }
        Pass
        {
            Tags { "LightMode"="ForwardOnly" }
            Blend [_Src] [_Dst]
            ZWrite [_Write]
            CGPROGRAM
            #pragma target 4.5
            #pragma vertex studioVertex
            #pragma fragment studioFragment
            ENDCG
        }
    }
    Fallback Off
}
