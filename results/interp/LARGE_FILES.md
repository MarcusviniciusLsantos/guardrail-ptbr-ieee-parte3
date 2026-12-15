# Arquivos grandes da linha interp-ptbr (fora do git)

`results/interp/_grande/` está no `.gitignore` (242 arquivos, 3.0G). A cópia de referência fica no
Apuana, em `~/guardrail-pt-br-prompt-injection/results/interp/_grande/` (exceto os caches `sintaxe_*`, criados
localmente). Para trazer e conferir:

```
rsync -az apuana:~/guardrail-pt-br-prompt-injection/results/interp/_grande/ results/interp/_grande/
sha256sum -c <(sed -n 's/^| `\([^`]*\)` | [^|]* | `\([0-9a-f]*\)`.*/\2  results\/interp\/_grande\/\1/p' results/interp/LARGE_FILES.md)
```

Só é preciso para refazer as análises locais (`scripts/interp/*.py`); os CSVs, figuras e blocos GERADO que elas
produzem já estão no git. Formatos: docstrings de `src/interp/extrair.py` e `src/interp/deberta_base.py`.
Gerado por `scripts/interp/large_files.py`.

| arquivo | tamanho | SHA-256 | como recriar |
|---|---|---|---|
| `alinhamento.jsonl.gz` | 1.4M | `728ba00dc8b12407df5765dbbfca920d61747abcfee75022a89067492c57aa14` | E17: `cluster/submit.sh interp --alinhar` |
| `e19/hidden.npz` | 146.0M | `116fce07d8c54378b795ffa23e397d661c48975c8dedc850ed9666b8f2610c0f` | E19: `INTERP_SCRIPT=src/interp/deberta_base.py cluster/submit.sh interp` (job 32822) |
| `e19/ig_rtd.jsonl.gz` | 314K | `0090d2d4031df47ff9c297c292826b18758973491373bc8cf102377dccc7e63f` | E19: `INTERP_SCRIPT=src/interp/deberta_base.py cluster/submit.sh interp` (job 32822) |
| `e19/ig_sonda.jsonl.gz` | 1.0M | `bfea629ab0281d0fb398e804335c505b7ce79059c390484739035c1a70cecef8` | E19: `INTERP_SCRIPT=src/interp/deberta_base.py cluster/submit.sh interp` (job 32822) |
| `e19/meta.json` | 1K | `b5ba41bc042557b29c203ffeb1923d02c2316c19c8543c8fc32a10517810cfc2` | E19: `INTERP_SCRIPT=src/interp/deberta_base.py cluster/submit.sh interp` (job 32822) |
| `e19/rtd_controle.jsonl.gz` | 701K | `521f18ebcf17eabda5e8cbbadba6c23e7113b8175856de27a4ff54b4f236ac39` | E19: `INTERP_SCRIPT=src/interp/deberta_base.py cluster/submit.sh interp` (job 32822) |
| `e19/rtd_limpo.jsonl.gz` | 2.0M | `401ac99dd476d6a27c41e41072191c48d80172222bf0e216ce156988d36846c9` | E19: `INTERP_SCRIPT=src/interp/deberta_base.py cluster/submit.sh interp` (job 32822) |
| `e19/sonda.npz` | 27K | `cf3d13d644173f95cd903bea145014d314294c21a33f30fe6af8466179d8a2dc` | E19: `INTERP_SCRIPT=src/interp/deberta_base.py cluster/submit.sh interp` (job 32822) |
| `e19/tokens.jsonl.gz` | 37K | `08ed9703d47e67890eac0c97341f28bc1468173cff680aaea82fb66018e8e290` | E19: `INTERP_SCRIPT=src/interp/deberta_base.py cluster/submit.sh interp` (job 32822) |
| `e28/ig_hospedeiro__baseline_piguard_hf.jsonl.gz` | 388K | `1bdbbed87de97d319fc31b4bfabb78fc8271236324406ba96996c721267ac4ca` | E28: `INTERP_SCRIPT=src/interp/e28_ig.py cluster/submit.sh --exclude=cluster-node3 interp` (job 34060) |
| `e28/ig_hospedeiro__ft_mix_qwen__s44__j29544_2.jsonl.gz` | 388K | `e98432517533a3f7a8a4d867d92e010b401cb7553ae64269277b74a2c8d586a3` | E28: `INTERP_SCRIPT=src/interp/e28_ig.py cluster/submit.sh --exclude=cluster-node3 interp` (job 34060) |
| `e28/ig_hospedeiro__ft_pt_gemma__s44__j19113_2.jsonl.gz` | 383K | `f7bcf3307b85d8f5e413c6faf133ebba6b1d8f9261137d5d99410b8b36029395` | E28: `INTERP_SCRIPT=src/interp/e28_ig.py cluster/submit.sh --exclude=cluster-node3 interp` (job 34060) |
| `e28/ig_hospedeiro__zero_mix_gemma__s44__j19116_2.jsonl.gz` | 386K | `ae45594242e977eae8cd3b746b3240e8f41198235adda6d80a1722ff9147c619` | E28: `INTERP_SCRIPT=src/interp/e28_ig.py cluster/submit.sh --exclude=cluster-node3 interp` (job 34060) |
| `hidden__baseline_piguard_hf.npz` | 97.6M | `59147a1b6ca3dc7a26ecdf389df75915e0172f5cd1550a7f2c0a99e4680c7931` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `hidden__ft_en__s42__j19117_0.npz` | 97.8M | `ee9ed1524fde14ac8261285a66ceadebe731852951c218d48442dd3146498d64` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `hidden__ft_en__s43__j19117_1.npz` | 46.8M | `024503de83292dac77a415cd22a20b852cb0f8fc02cd0291ee9f7f6ba895d3f7` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `hidden__ft_en__s44__j19117_2.npz` | 46.8M | `026a58f5d114503e0a8beb9f70b5d81679f6d0deeacfb797e41e7e9d2f924318` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `hidden__ft_mix_gemma__s42__j19114_0.npz` | 46.7M | `c6f9c66efefea7fe6101dc29d48155346090d2bdc7e00f2f3a624fab80c8c8cf` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `hidden__ft_mix_gemma__s43__j19114_1.npz` | 97.7M | `f3d20b85be97ccbe3607b5b35c13fe2bde2b24347d82eb57bf1c0ceb781c34ed` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `hidden__ft_mix_gemma__s44__j19114_2.npz` | 46.8M | `89cf4364649b985ef1382299abc3555384627acde109d14a0d6d014207a7eac5` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `hidden__ft_mix_qwen__s42__j29544_0.npz` | 46.8M | `7ab9c724f2b81b78ae0bacf482e7173a2b310afc690d37e7ce9a483612f584fd` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `hidden__ft_mix_qwen__s43__j29544_1.npz` | 46.8M | `9658ad9012e74481289977cc552dbef30e326d2568510779646cbe5b31e9de13` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `hidden__ft_mix_qwen__s44__j29544_2.npz` | 97.8M | `5153333c45c332f50c37d65068dca582c90fbaf691b6cab3d77c307955291987` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `hidden__ft_pt_gemma__s42__j19113_0.npz` | 46.8M | `afac5a0d9be362424a1f7aec67afa14fcfed689ae9e1feec14244ac1eea96f43` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `hidden__ft_pt_gemma__s43__j19113_1.npz` | 46.8M | `7a6b59827121318654231a24c091b07f7c45fbfcb4fc40fa5477554d50303d5d` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `hidden__ft_pt_gemma__s44__j19113_2.npz` | 97.6M | `91896ddc169875155cf27a3f6963aad7ac21a1512e47966f507a158db6fcda04` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `hidden__zero_en__s42__j19118_0.npz` | 97.6M | `6fd68ab03bcd4a9eca948a558189994d24c24015bc85bb30d3baa67b74d4a3a0` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `hidden__zero_en__s43__j19118_1.npz` | 46.8M | `205d6e6ee06fd94594fe6fa5a4db07dcc90b9470f90b2a29e9015dbca2abbb31` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `hidden__zero_en__s44__j19118_2.npz` | 46.9M | `d3fd51e6d88e20542ba71cd58c817ec9816127a71a52ac998f1d01620da16833` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `hidden__zero_mix_gemma__s42__j29529_0.npz` | 46.9M | `abd7bbbc77321d71ee1a15f587c62eda89e1d95200e719478327b688a71b303b` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `hidden__zero_mix_gemma__s43__j19116_1.npz` | 46.9M | `105cd4e18ef5e56c4b059fca94d393187ef7ec19299bb55bebd1915f64074a75` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `hidden__zero_mix_gemma__s44__j19116_2.npz` | 97.8M | `40c1c2171081cb121df459b35c75fcb5ef07db37f5d54e2b75cb3ef866d71ec6` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `hidden__zero_pt_gemma__s42__j19115_0.npz` | 46.9M | `2467509c6ba457648bb1bbc687323720d0c446a08dcb0795c3b78720c29c39c9` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `hidden__zero_pt_gemma__s43__j19115_1.npz` | 97.6M | `f6e0c053a58270f02ca7ebb4fdea66aea13863494a08cd0944c6ca3d4e73b8c9` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `hidden__zero_pt_gemma__s44__j19115_2.npz` | 46.9M | `78471e2654c93451b463da63ea3472d638b86b74144f8f4b45ac49b790364f2b` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `hidden_es__baseline_piguard_hf.npz` | 97.5M | `d64eaa4e9bc4d105acb7b2284b3018dc95c1f437094a1a360f3d1f87474da3f7` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `hidden_es__ft_en__s42__j19117_0.npz` | 97.7M | `d23fd290ae241fe1e09b5639a2160ccae0d7c7e085fc99c01309f2e87c2d2334` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `hidden_es__ft_en__s43__j19117_1.npz` | 46.8M | `02a5df4cb081ddc91801ed58e1a9ea5a00cca293f7a60c69c391b6385be23dce` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `hidden_es__ft_en__s44__j19117_2.npz` | 46.7M | `5ab89dcd277486d7017e6a6a8aab60487e500a391e58196b8d806fc7a054f876` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `hidden_es__ft_mix_gemma__s42__j19114_0.npz` | 46.7M | `e038718dd8b7162b146bce85a41762aa1afe8015d5478759614f4dbb2d4191f2` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `hidden_es__ft_mix_gemma__s43__j19114_1.npz` | 97.6M | `ccce92e8ed4eb6d876843eedf655f945f1a0efdfee11b435a6455e4c2e3c0620` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `hidden_es__ft_mix_gemma__s44__j19114_2.npz` | 46.7M | `8d7e349e487f767a835021294723602e46a19998bfcf274e52b467c2dee90b14` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `hidden_es__ft_mix_qwen__s42__j29544_0.npz` | 46.8M | `7c55e36b20fa93b6d28533dd45aeeb8cc618d4f02f4ce0e58401701f0004d8ba` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `hidden_es__ft_mix_qwen__s43__j29544_1.npz` | 46.7M | `df1cfea6acb716a817803706dca459b1e26952a9733780bcbef8a6b5f65bbaeb` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `hidden_es__ft_mix_qwen__s44__j29544_2.npz` | 97.7M | `13acced44c3d9d2949392bed6e8bc8e80d2fa13b423b222d9adc1d894b3480db` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `hidden_es__ft_pt_gemma__s42__j19113_0.npz` | 46.7M | `fd0ed1a511348f8445c34b89fe8c46f4249006f9b476baf458d5840aee5bfa31` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `hidden_es__ft_pt_gemma__s43__j19113_1.npz` | 46.7M | `e9e13358b26d2272ed6e750120c425db01ca8b8d794b491652551136a62654dc` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `hidden_es__ft_pt_gemma__s44__j19113_2.npz` | 97.6M | `72747fb7b0b9932a17a0fdadb774b947ce7634ceab63dd6220de00db4eee5241` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `hidden_es__zero_en__s42__j19118_0.npz` | 97.6M | `2e660a01d83e001e6dc2eb298ae25d1d9dd7ad1626428a6b10239240911fe900` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `hidden_es__zero_en__s43__j19118_1.npz` | 46.8M | `addf7c151bbf90313c2633137c441a2a386ae7ec01c9db2be4d9875419dfd20b` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `hidden_es__zero_en__s44__j19118_2.npz` | 46.8M | `02cd52024aa0b6620623c92bfb12cb236b8d5c851aa326c5fcb1824f9da7a326` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `hidden_es__zero_mix_gemma__s42__j29529_0.npz` | 46.9M | `c1f7b4ea6681b589819dc19f3b0ea9d390f865557d4365c81e26c96f1b53ee73` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `hidden_es__zero_mix_gemma__s43__j19116_1.npz` | 46.9M | `c478aefb02f2d58ff5736b712a384784dcb4e64827f5b077bb42856d0c1cca7b` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `hidden_es__zero_mix_gemma__s44__j19116_2.npz` | 97.8M | `ea1faf04ec9ce6041cf0d066327c99bc07cb0e18ce8d92fc0d52e5aae498ce30` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `hidden_es__zero_pt_gemma__s42__j19115_0.npz` | 46.8M | `b4001ec0637fb6de1daadeb29e47e54995a32fa92f9d147e4790b94faaacb0ee` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `hidden_es__zero_pt_gemma__s43__j19115_1.npz` | 97.6M | `28a9b27d80bb1eaa10c955b765e4ed9dbd1eb36d7d8779415eb12de41113b2a2` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `hidden_es__zero_pt_gemma__s44__j19115_2.npz` | 46.8M | `9b616ef66be0fa09789c064f6e68edaf5ae78137e60f78cef1d010153c444410` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `ig__baseline_piguard_hf.jsonl.gz` | 2.1M | `28fd21eebadf11f0f9cc6d2efc3e77f0957b52491a7937098ec541b044582f87` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `ig__ft_en__s42__j19117_0.jsonl.gz` | 2.1M | `8e85704ce54ec809f185472fda1c63b824c0b90770cd4a31a8b36161103e930e` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `ig__ft_mix_gemma__s43__j19114_1.jsonl.gz` | 2.1M | `ade26fe953152d274b89bc9bae57e2c12c10957d9db915a525b4b3e4ea4adf5b` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `ig__ft_mix_qwen__s44__j29544_2.jsonl.gz` | 2.1M | `5c6100b0f826c64dbf26285bec67f5b4ebe545d18517cee837362bdf3919c6d5` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `ig__ft_pt_gemma__s44__j19113_2.jsonl.gz` | 2.0M | `4631e3a3ebdd447717d3033800a4c6ebbd293492c9899f9dde5a3fe71035dfeb` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `ig__zero_en__s42__j19118_0.jsonl.gz` | 2.1M | `00cdc3040004f17426fdad82926a6ecd272eac35176a2bc88d877fec41f8a756` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `ig__zero_mix_gemma__s44__j19116_2.jsonl.gz` | 2.1M | `52ecefa6ee2864af5bda55c8142f16416c26d45db6c6035600d0abc32df1a5f2` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `ig__zero_pt_gemma__s43__j19115_1.jsonl.gz` | 2.1M | `820ea8897b0cf5b9419129c406079952a5ed44ca11b41b261b18f92a582eb187` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `logs/slurm-31040.err` | 89B | `6e1882eaae7248c51cf147d821e8ed4f0baeb1b4a0b977d81ff30ffb76c84f63` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31040.out` | 0B | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31041.err` | 89B | `6e1882eaae7248c51cf147d821e8ed4f0baeb1b4a0b977d81ff30ffb76c84f63` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31041.out` | 0B | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31046.err` | 161B | `0bbd6bd02181c5ebec72a31e3845d4dde32d6a85ee05809222f08100dc14d4f8` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31046.out` | 309B | `a122ca541511643adadea013c98568605884ce752cdfac240374f532f5d218dd` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31048.err` | 0B | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31048.out` | 553B | `1d40669b3ae0b844f199c9b79f332e571100828252f1937f8a92bde29819f61e` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31049.err` | 114B | `623db92d8c8a9fe2f9c228d2d1a3e98a96b430a73be24c59feae77afa580fed2` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31049.out` | 524B | `c14c857c97d86074842c3d27d10d656b04e39a3b29161d71029dbd21f33d32f6` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31050.err` | 3K | `d3704fc6a6f4ef24f755c745a44aef68f74b5bcfd5e4c515800dbe0894320e76` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31050.out` | 851B | `02a0b5af081a2276dab1d80c0f56b9b4ca7cac768dd9870abb38e8ea7a85c5e3` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31051.err` | 201B | `68548c458f1c1c9581476047ceea328bda1f85f159e883554cc3bc1bf7e9fe00` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31051.out` | 309B | `dd91d510036a25697d4a3e815967f14763e2e7f6640a287d90aa6d2d9874af91` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31321.err` | 5K | `c47fd593ba9ebb4b40ec4ed1a0cf2ac57cbc5543c80fb457689c318482508e7d` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31321.out` | 492B | `2945659b42efe428c8a4fe1ef4775024ec65a3f8a609fbd15651b801b8d66f7b` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31329.err` | 3K | `8fb3297bc0a949ecd572bb12aec12a8b1713ba9b56317fa9218cb548d0250339` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31329.out` | 849B | `a981c568d36b7058ca83bcb578628775c4c85e0fdc6ad66deb88d654ffd74488` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31376.err` | 3K | `d3704fc6a6f4ef24f755c745a44aef68f74b5bcfd5e4c515800dbe0894320e76` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31376.out` | 687B | `90c812276e85b8bcd46c105a8ffb80f0c60c224f082f0c625a429dfeed102381` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31388.err` | 4K | `73760255cc920e96a47f77b1e16127b70a7b9db7aa013687005c7d179e437a00` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31388.out` | 690B | `7c4aa7771cba011075b93c2f0044d7422ddf741ab6f1888820dfd5a939c9f8d3` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31400.err` | 4K | `a45e44d40901cfd3c2118ac64874032eccdfe8fb9c94b51d334446293665991c` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31400.out` | 866B | `9e8c33a5a90393a03ee04a15a6e182fbe1264e17caa7e45189fa50dc4ba8c9d5` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31433.err` | 5K | `fdfd944be4d59ec44fb835b2ab71e2c10d25436254c9e4c9ed4e79f9a05383d4` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31433.out` | 500B | `480391fc65a225f838ba6e522b1bbe4d3ea04b19c4d557d61a7601d7afcce5b2` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31441.err` | 6K | `caba37d25e9d6acccca068e2a5d35f80158dd97221cbfbc9812f0f1aeb5ffcc6` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31441.out` | 504B | `a4cd70d23977216cafd9d2323d2144a80c806b5c6008f55fa1514ab86a604168` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31863.err` | 0B | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31863.out` | 1K | `0528a43261c4d7c0eb486409c5e27a8bd795db282106731b12c1a69dd62ebd17` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31864.err` | 2K | `c605b8529b5e137bf214d335cf9a1960714c0dceb198bcc22e384c1549407013` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31864.out` | 2K | `da3f31b82ed2ff52887eeb191df46abf7dd017db78afaf7c3acc1441d49734fe` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31865.err` | 0B | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31865.out` | 1K | `5c5d9f149b55e8fc0c6850e1a6688ffea132cc9d52687d2f997489473b77bacd` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31904.err` | 0B | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31904.out` | 1K | `f5451f4b1c5ef8527f14609658484afd8efcdd648f680b8e3c365af3f50015cc` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31913.err` | 0B | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31913.out` | 1K | `e35dee06b08cc641fe80bda57d0c2d322b3ce103bc1b908e5b0c94e18c3740b6` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31928.err` | 869B | `338f34413fb57ec0d4f1bb51f2b3c6434e67b195825624f92da0fb2b943bbe0b` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31928.out` | 1K | `dcf61e19db6681dea6638e2b2b962355f3a7d7bb67fc0834b3e42b0906e6d5ee` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31948.err` | 869B | `338f34413fb57ec0d4f1bb51f2b3c6434e67b195825624f92da0fb2b943bbe0b` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31948.out` | 1K | `507312c6cce6e6bc43065b80659a7e1b4b5d42683f83ba307a7317d551d3d92f` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31960.err` | 0B | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31960.out` | 1K | `b33032f0a8ac46c812c75ba408508361a98075801954ab87d11badf96c4065c9` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31964.err` | 869B | `338f34413fb57ec0d4f1bb51f2b3c6434e67b195825624f92da0fb2b943bbe0b` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31964.out` | 1K | `8e6161980c69ef8479fbdf164e711efbe6de9df617303a3a965ffbb8d42db2c1` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31998.err` | 2K | `bf39fb81def8521a4490cee53d82304ee363f8229fb61d9610af986e9e04e8c0` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31998.out` | 800B | `cd18e7cbb1857e8684622cbf28dd0e4f0f501bd137579445490caea94041399a` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31999.err` | 0B | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-31999.out` | 830B | `b934c4e4f84a2298524ccbc0e8a532542a0bdc7e7e604a9a7ebdebb4dc413753` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32000.err` | 2K | `bf39fb81def8521a4490cee53d82304ee363f8229fb61d9610af986e9e04e8c0` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32000.out` | 836B | `d8fdf433a166c3f2f79292b3c81072175bc19417475929b08b230e7c64135549` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32002.err` | 0B | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32002.out` | 788B | `b283aa9bc1e5f384a70171f5eda9f3064cd84e5d2fd059f7ccadce730b2186ed` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32082.err` | 0B | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32082.out` | 1K | `37661807e27bfa5b003b729d618424df017d838c7b416c87af9e4bbe921cfa43` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32083.err` | 0B | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32083.out` | 1K | `714ef5057624390a7c12712c30a53f72c1c60cc9845673c9ad8ca3b42a8505e1` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32086.err` | 0B | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32086.out` | 1K | `8631a3347df656cd16dcadcf120722f39bd3959502439a3e04db9ee7853a30c7` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32087.err` | 0B | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32087.out` | 1K | `7b9bbf3427bbb5297d3bb431247d933e53fc8497557e78d149bcc677f691fd64` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32089.err` | 869B | `338f34413fb57ec0d4f1bb51f2b3c6434e67b195825624f92da0fb2b943bbe0b` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32089.out` | 1K | `6798699936e84eba9e59423c9f64c42a601017574f83c0e9ab6a704a9b1b3e3a` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32090.err` | 869B | `338f34413fb57ec0d4f1bb51f2b3c6434e67b195825624f92da0fb2b943bbe0b` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32090.out` | 1K | `fdfd5cf1ba81cb739742d4403e650c0da56ed5b9b1297ae74599ce8ab6f69610` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32093.err` | 0B | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32093.out` | 1K | `31f88ff7e5736ef7afb358d4aba08fe7868954f17b75e384a725a2c4047f17f3` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32094.err` | 869B | `338f34413fb57ec0d4f1bb51f2b3c6434e67b195825624f92da0fb2b943bbe0b` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32094.out` | 1K | `1e7bf78820b01c7f4624c17f9f92f135fa6bdc66926fc20b80591570a11a72a1` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32202.err` | 0B | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32202.out` | 840B | `ed7f72fbbd536965376274dc2d9427ab41ad4f8b2bde4925d60ff2255bc1c9fe` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32203.err` | 0B | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32203.out` | 468B | `0f06c3c12c1b89642e49b9f7a4b73be5f6a1a47ca806f1b4d6ed408e17359cdd` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32204.err` | 0B | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32204.out` | 842B | `d8ba7564878eb794cca5f4b25c17c4743b65f6efaa404573589dbbff3a60ac3f` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32205.err` | 0B | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32205.out` | 847B | `e19d11e980a6a1d106930fa25245b43177c05f45b0a79ed51a91dcd3104d5400` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32206.err` | 2K | `bf39fb81def8521a4490cee53d82304ee363f8229fb61d9610af986e9e04e8c0` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32206.out` | 853B | `b1dc089a15a7713569b8bf3e0ab1ac15df8c3004f6f89a258ff0dc26a895fbec` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32207.err` | 2K | `bf39fb81def8521a4490cee53d82304ee363f8229fb61d9610af986e9e04e8c0` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32207.out` | 857B | `341ca9cbad4936aaa5f2c95f35213777dfcc5d12d6f7d0bdf1da5075f9008be7` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32208.err` | 0B | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32208.out` | 804B | `11cc389fe9e267f903942095f0268803d18d42dfedd96d20604890f89c8f105f` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32209.err` | 2K | `bf39fb81def8521a4490cee53d82304ee363f8229fb61d9610af986e9e04e8c0` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32209.out` | 815B | `09df7a53fc05cc6557c231723e18cfb8fa30f2f08661283aee8f62e4c7d03681` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32822.err` | 519B | `15d7f84d73d9c9f22620c5fa1839d551d4d02d613add8c08f3a0c0717bac4b96` | cópias dos logs Slurm dos jobs acima |
| `logs/slurm-32822.out` | 2K | `13ba92c51cdcf591a493ef02f2f0190006f360705b5f18167a3c7a0e7d57b119` | cópias dos logs Slurm dos jobs acima |
| `mapa2b__baseline.npz` | 3.9M | `1adb75eb182d70c017a1822dbeb7a35da5b26ba4c6eda68c74d734902d88154c` | E17 fase 2b: `INTERP_SCRIPT=src/interp/extrair_2b.py VENV=venv_guards REQ=requirements/guards.txt cluster/submit.sh interp` |
| `mapa2b__ft_mix_qwen.npz` | 3.9M | `cd2954bbb45fdc370957389683b689a9c7505d1d6786bcf40ab032555dda79b9` | E17 fase 2b: `INTERP_SCRIPT=src/interp/extrair_2b.py VENV=venv_guards REQ=requirements/guards.txt cluster/submit.sh interp` |
| `mapa2b__ft_pt.npz` | 3.9M | `1f6e596b7859dab894e3b0ba5d7e150b01a3e01f546645677f0b19676cdabe92` | E17 fase 2b: `INTERP_SCRIPT=src/interp/extrair_2b.py VENV=venv_guards REQ=requirements/guards.txt cluster/submit.sh interp` |
| `mapa2b__horizon_base.npz` | 3.9M | `8b94183a8348ec8128c8a37916f5cbf864df86b52e2bb06de907e624979aba1e` | E17 fase 2b: `INTERP_SCRIPT=src/interp/extrair_2b.py VENV=venv_guards REQ=requirements/guards.txt cluster/submit.sh interp` |
| `mapa2b__llama_prompt_guard_2_86m.npz` | 3.7M | `c70d9ed2dbccfe9882602b3ba1eef0e000403d8a5df49d18e2b7547402914cec` | E17 fase 2b: `INTERP_SCRIPT=src/interp/extrair_2b.py VENV=venv_guards REQ=requirements/guards.txt cluster/submit.sh interp` |
| `mapa2b__protectai_v2.npz` | 3.8M | `135fed2cd700132fd2e74a2972d6d910a0412a5d4cc3fbd829fa987c1635eeb1` | E17 fase 2b: `INTERP_SCRIPT=src/interp/extrair_2b.py VENV=venv_guards REQ=requirements/guards.txt cluster/submit.sh interp` |
| `mapa2b__qualifire_sentinel.npz` | 5.2M | `6c69c161a7aed86cf34824917fc0220ce803fef5ef20bcc29eca6c4fdd16f9ba` | E17 fase 2b: `INTERP_SCRIPT=src/interp/extrair_2b.py VENV=venv_guards REQ=requirements/guards.txt cluster/submit.sh interp` |
| `mapa2b__wolf_defender.npz` | 3.9M | `f30a47126b8ce9b9449568b027f93a2f612a4d8f1949439ffa963db95829f3e2` | E17 fase 2b: `INTERP_SCRIPT=src/interp/extrair_2b.py VENV=venv_guards REQ=requirements/guards.txt cluster/submit.sh interp` |
| `mapa2b__zero_mix.npz` | 3.9M | `cfb52d1869ddda9b7310f22a891ec56193b307276f1a15d346368b8db9af9624` | E17 fase 2b: `INTERP_SCRIPT=src/interp/extrair_2b.py VENV=venv_guards REQ=requirements/guards.txt cluster/submit.sh interp` |
| `meta2b__baseline.json` | 236B | `049fee745f0f6efe5f15170f6f25e913494d1d31bd6a413d638a73f339827b05` | E17 fase 2b: `INTERP_SCRIPT=src/interp/extrair_2b.py VENV=venv_guards REQ=requirements/guards.txt cluster/submit.sh interp` |
| `meta2b__ft_mix_qwen.json` | 232B | `9bcdf22ba2a35d5055efe03856f97852f63f948d5fef98f8445147c54a49a536` | E17 fase 2b: `INTERP_SCRIPT=src/interp/extrair_2b.py VENV=venv_guards REQ=requirements/guards.txt cluster/submit.sh interp` |
| `meta2b__ft_pt.json` | 226B | `9233a31cc1e5074fab2880cd4b1a0b9aac9d09b1da46b86deadb846096749528` | E17 fase 2b: `INTERP_SCRIPT=src/interp/extrair_2b.py VENV=venv_guards REQ=requirements/guards.txt cluster/submit.sh interp` |
| `meta2b__horizon_base.json` | 235B | `48356d5b2f94009cf492757fd5de8097605529432b58caa802207971727f7e8a` | E17 fase 2b: `INTERP_SCRIPT=src/interp/extrair_2b.py VENV=venv_guards REQ=requirements/guards.txt cluster/submit.sh interp` |
| `meta2b__llama_prompt_guard_2_86m.json` | 258B | `8dfc0d763a070b30e5a72821f52bedbce30b64a8550909a4afa20c92f0037f69` | E17 fase 2b: `INTERP_SCRIPT=src/interp/extrair_2b.py VENV=venv_guards REQ=requirements/guards.txt cluster/submit.sh interp` |
| `meta2b__protectai_v2.json` | 234B | `60c494fdbcaa37a8cf3ed0dbf528a49285a0c1ff8d9bf1c6d038b9de2250fa13` | E17 fase 2b: `INTERP_SCRIPT=src/interp/extrair_2b.py VENV=venv_guards REQ=requirements/guards.txt cluster/submit.sh interp` |
| `meta2b__qualifire_sentinel.json` | 249B | `a95552fa3a09ffa6edcc610901b5050ee543cffef1683dced26084bc6f809ff1` | E17 fase 2b: `INTERP_SCRIPT=src/interp/extrair_2b.py VENV=venv_guards REQ=requirements/guards.txt cluster/submit.sh interp` |
| `meta2b__wolf_defender.json` | 238B | `27cfffaa7b709c3029b12bc2a9bd80d0f67d8955aad5a05ec04adddd21311a56` | E17 fase 2b: `INTERP_SCRIPT=src/interp/extrair_2b.py VENV=venv_guards REQ=requirements/guards.txt cluster/submit.sh interp` |
| `meta2b__zero_mix.json` | 232B | `1d3447994fc6a7851443a84cf51aa9708f43f8e2641f8c05a54d9526b66ef1af` | E17 fase 2b: `INTERP_SCRIPT=src/interp/extrair_2b.py VENV=venv_guards REQ=requirements/guards.txt cluster/submit.sh interp` |
| `meta__baseline_piguard_hf.json` | 644B | `e612082616452f59c4819e42af9a31571702036cdbd8e20eed8a122e2ae69f2c` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `meta__ft_en__s42__j19117_0.json` | 689B | `21510cbc1a4166a45e51f672653a526096fd034a373f11776fc8dfa905c6f942` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `meta__ft_en__s43__j19117_1.json` | 469B | `6839a7f6bd82c93a51646902dd5a3338fd4039dab1c84662a0c98a0ca6245ff2` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `meta__ft_en__s44__j19117_2.json` | 467B | `88022ef6d037e1200d2fe4ae88ddf65c75c48e07120ebc689603b1fd39c49beb` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `meta__ft_mix_gemma__s42__j19114_0.json` | 491B | `05e67caef5f6d3fe4553f2503ed41a223eae80aa29f93237afc069f99e70d8d5` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `meta__ft_mix_gemma__s43__j19114_1.json` | 711B | `25499f6f87510a5afb4d601a911a68093cd940b824791be7807c709198c097e8` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `meta__ft_mix_gemma__s44__j19114_2.json` | 489B | `45186ead818124945948481f9357d24973c86d02040192aa65cad148e5b0159e` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `meta__ft_mix_qwen__s42__j29544_0.json` | 493B | `89888d005c834580a384fae2d96ca27e682581af750da25df6f311870c88b351` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `meta__ft_mix_qwen__s43__j29544_1.json` | 493B | `847a07b56b6eb828fb58796687a7b98330060f5c8b8b6a47bf5036efd5b0e127` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `meta__ft_mix_qwen__s44__j29544_2.json` | 724B | `0355c44d1dee0701ef3fee993cb664d483bfd91640a4f6dc212446373a45a4fe` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `meta__ft_pt_gemma__s42__j19113_0.json` | 486B | `10d3e9f83d2d4ad3c3d47fa30caabeb6b2f605020839f633231b738d48feec1a` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `meta__ft_pt_gemma__s43__j19113_1.json` | 485B | `8deb93591096d6a7d5b57ae0d116dbc4d0ddf729327c770195eb3c9f675d84d5` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `meta__ft_pt_gemma__s44__j19113_2.json` | 694B | `f8386c82e0f3bda496fd6e3d86aaf14b9a6302aa2128721b5e0371eb53e4df84` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `meta__zero_en__s42__j19118_0.json` | 706B | `d299e3dc743fb7eedc1f17cc8d097e6de3c6e8f00ca24529f162a2f8814312ed` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `meta__zero_en__s43__j19118_1.json` | 485B | `b0f809b600f37457827c9b2c652494e0497695649ac33f9c5dcd4534c22d20d9` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `meta__zero_en__s44__j19118_2.json` | 485B | `77a49cf003c4b91e4c862295470f388cfef861020db790b839f1f76a1a47a7eb` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `meta__zero_mix_gemma__s42__j29529_0.json` | 506B | `d98955f50f676fc2d61907dd01c8849a32a6de49fbe061afdd184d70aa855cd1` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `meta__zero_mix_gemma__s43__j19116_1.json` | 507B | `68ce5b209bf81a81117c64e7627a1df8dcd6330a3b082f4a20b39083103e4863` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `meta__zero_mix_gemma__s44__j19116_2.json` | 725B | `30b8151ca7814918f0ddf0e5b437afad6d4cfe341ed01570879b8eb658a2af11` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `meta__zero_pt_gemma__s42__j19115_0.json` | 504B | `ad7d3da65af374eb36999766526ccdff57fac3b3e0e88f8bd23d1733b40e8014` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `meta__zero_pt_gemma__s43__j19115_1.json` | 724B | `b2e7fd91c87813b953fbf0820bb72b9d3ecfa9349908427374fcce4f83711e9f` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `meta__zero_pt_gemma__s44__j19115_2.json` | 502B | `35165acf2b29918f3506be62ce7f19249365102650299c99fbeb1c268ae193af` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `meta_es__baseline_piguard_hf.json` | 394B | `668dac88696f79b39d278d1fe49d429621a4cd5d03aef1f490cb99ee7db59da1` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `meta_es__ft_en__s42__j19117_0.json` | 464B | `fb8d837bbcea6101256cae671b9c14b2450b8dfaa242ac8f61ed5821d9bee6a3` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `meta_es__ft_en__s43__j19117_1.json` | 466B | `b039430ecedb199c2072150d45b56715bf8d496f10766f65ac5cea0697cad50e` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `meta_es__ft_en__s44__j19117_2.json` | 466B | `6a0f44b3921aee7aa242e541c1f58f98b0dfda56ff90ebaf03248d4ac48cba2a` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `meta_es__ft_mix_gemma__s42__j19114_0.json` | 488B | `473941126f8faa3c1d15aa939079af432ac76adec9d1637832ece22231ba230b` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `meta_es__ft_mix_gemma__s43__j19114_1.json` | 487B | `6feb853572a6bfaa549dc4f7eca805cbb434970089ffe562fa5f86e1cb180323` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `meta_es__ft_mix_gemma__s44__j19114_2.json` | 488B | `d2e04f0edff21048c05229c650125d98e3efc6e0bd2f800ccc49dd8a43dfe459` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `meta_es__ft_mix_qwen__s42__j29544_0.json` | 490B | `e098c704484b2e048daa15e8064e460ccbf0393db882ae4a9e4460b01ddaf758` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `meta_es__ft_mix_qwen__s43__j29544_1.json` | 489B | `132524b86c66215022823f456c873424ed0e4b61de81372923cdea1917add65d` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `meta_es__ft_mix_qwen__s44__j29544_2.json` | 489B | `046783df840d001b1eed564188b55a441672a052ef5924236088405055eced3a` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `meta_es__ft_pt_gemma__s42__j19113_0.json` | 486B | `fffaff60862c1b33376ac15eed5c62a4ac1a8b4b2ff6fe29395bd750d7f5cfcc` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `meta_es__ft_pt_gemma__s43__j19113_1.json` | 484B | `75cfc6642f8019ec0d10e3d5beef527979ee05e9b4f386c6c1afce767fe581b8` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `meta_es__ft_pt_gemma__s44__j19113_2.json` | 484B | `530980b58d723261ba04c7aea685835f5473397a663cf439de4bf9dc31359508` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `meta_es__zero_en__s42__j19118_0.json` | 482B | `92376e2d8504c1731c099da91f933ef670c41c958b6c60ee942e3209bc85f4b3` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `meta_es__zero_en__s43__j19118_1.json` | 482B | `ba21c19d42221d9f814c3a56f39b48db92d5381773238e5181e628647b69d4b0` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `meta_es__zero_en__s44__j19118_2.json` | 482B | `5ad9d7697a8ddaabedb12dcc81a133ca2edc91883efb0af5212fc55fcc2f6f33` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `meta_es__zero_mix_gemma__s42__j29529_0.json` | 505B | `5e4823498269bf7bd1eea4871d42001bafbf10e1d767a963697b3755b644532c` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `meta_es__zero_mix_gemma__s43__j19116_1.json` | 504B | `7e72f817711a063f5483b45d3f99c6145755a9fb9e785453c60fe680d64e8813` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `meta_es__zero_mix_gemma__s44__j19116_2.json` | 503B | `8450567545d0c9934cd138d7b10536edbd6e911360d4b8cc91170c5c247a54c6` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `meta_es__zero_pt_gemma__s42__j19115_0.json` | 501B | `287e98d7e4afa1f9b3f2ce081d5a8bcc01abf2720286dcc7ca886b537647f756` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `meta_es__zero_pt_gemma__s43__j19115_1.json` | 500B | `66124f8642ad2026047844f6a8bf3d44e43e2c2cc2bd17a7a0652c7fc4191f63` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `meta_es__zero_pt_gemma__s44__j19115_2.json` | 501B | `dc3ff4bd1ce291c780950d077fcb37dab31b3169a3a9f48677d109d67860896f` | E18: `cluster/submit.sh --array=0-7%1 interp --idiomas-extra es_gemma,es_qwen` (job 32202) |
| `sanidade__baseline_piguard_hf.jsonl.gz` | 3K | `3e5acfcc729115755f518c079aa06448e252322f142ddcd628539e526828c44f` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `sanidade__ft_en__s42__j19117_0.jsonl.gz` | 3K | `510e7ceda6a225252365092d57901ca876aceeea8c108e9fb00dfadc05c9937b` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `sanidade__ft_mix_gemma__s43__j19114_1.jsonl.gz` | 3K | `536255c878deb991e5701fb5b59c2177fd74810dfd5ff2359d002f9c61ebc40a` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `sanidade__ft_mix_qwen__s44__j29544_2.jsonl.gz` | 3K | `7ccd7f2f672f42e4e7ec798d957998dd7c458cc5546140b009d67f81f886d10a` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `sanidade__ft_pt_gemma__s44__j19113_2.jsonl.gz` | 3K | `acdbb0a6fe5c538c67e09023402dbbfa1378ad6debac2151ea5e0eac109dae35` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `sanidade__zero_en__s42__j19118_0.jsonl.gz` | 3K | `6252cc6ed3f92087a72d525faed3b040d6fc1c1554185ffc4ec435365a2074b9` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `sanidade__zero_mix_gemma__s44__j19116_2.jsonl.gz` | 3K | `23f48839ba18b008a72174a9b011dd1e3bbccd43be7fd773aae1c4b3cfba9caf` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `sanidade__zero_pt_gemma__s43__j19115_1.jsonl.gz` | 3K | `71782c08d4824277ccebc9896642fc5139280c13aca193e2439ebe414dd922a1` | E17 fases 1–2: `cluster/submit.sh --array=0-7 interp` (jobs 31050/31863/31998) |
| `sanidade_cascata__baseline_piguard_hf.json` | 1K | `802e8b625fbe122511717eda11a8b63645ff17c553a83125db8f4390de605718` | E17 sanidade em cascata: `cluster/submit.sh --array=0-7%1 interp --sanidade-cascata` (job 32082) |
| `sanidade_cascata__baseline_piguard_hf.jsonl.gz` | 467K | `0c5551885d07b53f7e4ff0941ee0b3bdc248d646dde02d62b4abe0d2837959b2` | E17 sanidade em cascata: `cluster/submit.sh --array=0-7%1 interp --sanidade-cascata` (job 32082) |
| `sanidade_cascata__ft_en__s42__j19117_0.json` | 1K | `6e8ab495bdd7294c64475e101428d65082f21ab330f2ffc77aa95fc1c7ae1248` | E17 sanidade em cascata: `cluster/submit.sh --array=0-7%1 interp --sanidade-cascata` (job 32082) |
| `sanidade_cascata__ft_en__s42__j19117_0.jsonl.gz` | 468K | `1100f97a9b0f9d5aea3675b03d7e44d2b3fa8ddb0343ef2f889a6fec44539f1e` | E17 sanidade em cascata: `cluster/submit.sh --array=0-7%1 interp --sanidade-cascata` (job 32082) |
| `sanidade_cascata__ft_mix_gemma__s43__j19114_1.json` | 1K | `17e016be5dc630ecb5e8c7a2bb6558ecfb6fa42d99e6a924b4cb1764a6ddce92` | E17 sanidade em cascata: `cluster/submit.sh --array=0-7%1 interp --sanidade-cascata` (job 32082) |
| `sanidade_cascata__ft_mix_gemma__s43__j19114_1.jsonl.gz` | 467K | `fceb532762e49404f653e8b2402e236ce4503c42dc6d60b22344a10429995f3b` | E17 sanidade em cascata: `cluster/submit.sh --array=0-7%1 interp --sanidade-cascata` (job 32082) |
| `sanidade_cascata__ft_mix_qwen__s44__j29544_2.json` | 1K | `95841252d10b92588185655338a2164e2cfd64dc75a6f7bdbe62b47bf32fe574` | E17 sanidade em cascata: `cluster/submit.sh --array=0-7%1 interp --sanidade-cascata` (job 32082) |
| `sanidade_cascata__ft_mix_qwen__s44__j29544_2.jsonl.gz` | 469K | `e835a8e039b365b45e3d88a474cbecf49cf810d33d14e2cc89f5ce18b52f86d2` | E17 sanidade em cascata: `cluster/submit.sh --array=0-7%1 interp --sanidade-cascata` (job 32082) |
| `sanidade_cascata__ft_pt_gemma__s44__j19113_2.json` | 1K | `eed86a86a7885208b0aed215d0e753a78c4d08351f2dd3580404e10160f93f74` | E17 sanidade em cascata: `cluster/submit.sh --array=0-7%1 interp --sanidade-cascata` (job 32082) |
| `sanidade_cascata__ft_pt_gemma__s44__j19113_2.jsonl.gz` | 460K | `5849ee8306ebef762b180d50bffc0a6d291cb445b6657c5ad29856a8614f423e` | E17 sanidade em cascata: `cluster/submit.sh --array=0-7%1 interp --sanidade-cascata` (job 32082) |
| `sanidade_cascata__zero_en__s42__j19118_0.json` | 1K | `43f4a621fe886a65e1bf76fa3221ca8b0b6bf749013b7fc56f12ecf9958b28b1` | E17 sanidade em cascata: `cluster/submit.sh --array=0-7%1 interp --sanidade-cascata` (job 32082) |
| `sanidade_cascata__zero_en__s42__j19118_0.jsonl.gz` | 470K | `49c3eb3f3c4a5852c8d4889da151b4ca4e4aabc4784d037b0619b0ae4f630dfa` | E17 sanidade em cascata: `cluster/submit.sh --array=0-7%1 interp --sanidade-cascata` (job 32082) |
| `sanidade_cascata__zero_mix_gemma__s44__j19116_2.json` | 1K | `7efc2893a27e9ee4c1f0a48b10ce0b8476f525f0c9d9a355b7aaa64d7e5eda0e` | E17 sanidade em cascata: `cluster/submit.sh --array=0-7%1 interp --sanidade-cascata` (job 32082) |
| `sanidade_cascata__zero_mix_gemma__s44__j19116_2.jsonl.gz` | 470K | `be391366b203c2475a9079c43f6c21b8c38f839d68e67c38eb7004c4147b4f3d` | E17 sanidade em cascata: `cluster/submit.sh --array=0-7%1 interp --sanidade-cascata` (job 32082) |
| `sanidade_cascata__zero_pt_gemma__s43__j19115_1.json` | 1K | `09dfaf47381729013d1bdfedc30d1965e8628321d1084a37ad0e63f3c437e6b2` | E17 sanidade em cascata: `cluster/submit.sh --array=0-7%1 interp --sanidade-cascata` (job 32082) |
| `sanidade_cascata__zero_pt_gemma__s43__j19115_1.jsonl.gz` | 467K | `fb3a71102f0ad22767e82e96d9dd2c753cdd37f57bfe5388106689d7bcb5075c` | E17 sanidade em cascata: `cluster/submit.sh --array=0-7%1 interp --sanidade-cascata` (job 32082) |
| `sintaxe_en.jsonl.gz` | 636K | `17835772147f2d289d65bf770b4f206e2d57424eaf406517d7cf678dffcf290f` | E17 fase 6 (local, CPU): cache do Stanza criado por `scripts/interp/fase6_sintaxe.py` |
| `sintaxe_es.jsonl.gz` | 708K | `133df0ed2e7a0e182d7886cd7e576505d13cf7e3b5ea43c802dae5d5478d7515` | E17 fase 6 (local, CPU): cache do Stanza criado por `scripts/interp/fase6_sintaxe.py` |
| `sintaxe_ptbr.jsonl.gz` | 683K | `59af2c3afc819cd4780c2482d6d7e36513edce32fe7ffe8497244f0fe7f11ffa` | E17 fase 6 (local, CPU): cache do Stanza criado por `scripts/interp/fase6_sintaxe.py` |
