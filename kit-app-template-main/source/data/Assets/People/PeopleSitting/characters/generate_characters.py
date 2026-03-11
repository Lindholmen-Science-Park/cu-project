"""Generate individual sitting character wrapper .usda files from Props + Animations."""
import os

CHARACTERS = [
    {
        "prop_ref": "SK_bwom20008m4_ANI.usd",
        "anim_ref": "Draken_ani_bwom20008m4_ANI_00012_AnimSequence.usd",
        "skel_name": "SK_bwom20008m4_ANI",
    },
    {
        "prop_ref": "SK_cman20003m4_ANIv00001.usd",
        "anim_ref": "Draken_ani_cman20003m4_ANI_00008_AnimSequence.usd",
        "skel_name": "SK_cman20003m4_ANIv00001",
    },
    {
        "prop_ref": "SK_cwom0309m4_ANIv00004.usd",
        "anim_ref": "Draken_ani_cwom0309m4_ANI_00007_AnimSequence.usd",
        "skel_name": "SK_cwom0309m4_ANIv00004",
    },
    {
        "prop_ref": "SK_bman21092m4_ANIv00002.usd",
        "anim_ref": "Draken_ani_bman21092m4_ANI_00009_AnimSequence.usd",
        "skel_name": "SK_bman21092m4_ANIv00002",
    },
    {
        "prop_ref": "SK_bman21096m4_ANIv00002.usd",
        "anim_ref": "Draken_ani_bman21096m4_ANI_00010_AnimSequence.usd",
        "skel_name": "SK_bman21096m4_ANIv00002",
    },
    {
        "prop_ref": "SK_bman21108m4_ANIv00001.usd",
        "anim_ref": "Draken_ani_bman21108m4_ANI_00006_AnimSequence.usd",
        "skel_name": "SK_bman21108m4_ANIv00001",
    },
    {
        "prop_ref": "SK_bwom0324m4_ANIv00001.usd",
        "anim_ref": "Draken_ani_bwom0324m4_ANI_00004_AnimSequence.usd",
        "skel_name": "SK_bwom0324m4_ANIv00001",
    },
    {
        "prop_ref": "SK_bwom0325m4_ANI.usd",
        "anim_ref": "Draken_ani_bwom0325m4_ANI_00005_AnimSequence.usd",
        "skel_name": "SK_bwom0325m4_ANI",
    },
    {
        "prop_ref": "SK_bwom0328m4_ANIv00001.usd",
        "anim_ref": "Draken_ani_bwom0328m4_ANI_00011_AnimSequence.usd",
        "skel_name": "SK_bwom0328m4_ANIv00001",
    },
]

PROPS_DIR = "../../Props"
ANIMS_DIR = "../../Animations"


def generate_wrapper(char_data):
    prop_ref = char_data["prop_ref"]
    anim_ref = char_data["anim_ref"]
    skel_name = char_data["skel_name"]
    anim_prim = anim_ref.replace(".usd", "")

    return (
        f"#usda 1.0\n"
        f"(\n"
        f'    defaultPrim = "Character"\n'
        f")\n"
        f"\n"
        f'def Xform "Character" (\n'
        f"    prepend references = [\n"
        f"        @{PROPS_DIR}/{prop_ref}@,\n"
        f"        @{ANIMS_DIR}/{anim_ref}@\n"
        f"    ]\n"
        f")\n"
        f"{{\n"
        f'    over "{skel_name}" (\n'
        f'        prepend apiSchemas = ["SkelBindingAPI"]\n'
        f"    )\n"
        f"    {{\n"
        f"        rel skel:animationSource = </Character/{anim_prim}>\n"
        f"    }}\n"
        f"}}\n"
    )


def main():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    count = 0
    for i, char in enumerate(CHARACTERS):
        skel = char["skel_name"]
        short = skel.replace("SK_", "")
        anim_id = char["anim_ref"].replace("Draken_ani_", "").replace("_AnimSequence.usd", "")
        filename = f"char_{i + 1:02d}_{short}.usda"
        filepath = os.path.join(script_dir, filename)
        content = generate_wrapper(char)
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)
        count += 1
        print(f"  Created {filename}")

    print(f"\nGenerated {count} character files in {script_dir}")


if __name__ == "__main__":
    main()
