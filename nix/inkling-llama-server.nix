{ lib, stdenv, fetchurl, autoPatchelfHook, autoAddDriverRunpath, cudaPackages_12_8, openssl
, release ? "b12966", packageName ? "inkling-llama-server"
, archiveHash ? "sha256-SAu7PFe5nTX+ynIGDnZiHv1ASmLT0nUc9KJSclbx7wU=" }:

# Install the server and its dynamically discovered CPU/CUDA backends together.
stdenv.mkDerivation rec {
  pname = packageName;
  version = release;
  src = fetchurl {
    url = "https://github.com/ggml-org/llama.cpp/releases/download/${version}/llama-${version}-bin-ubuntu-cuda-12.8-x64.tar.gz";
    hash = archiveHash;
  };
  nativeBuildInputs = [ autoPatchelfHook autoAddDriverRunpath ];
  buildInputs = [ stdenv.cc.cc.lib openssl cudaPackages_12_8.cuda_cudart cudaPackages_12_8.libcublas ];
  autoPatchelfIgnoreMissingDeps = [ "libcuda.so.1" ];
  dontConfigure = true;
  dontBuild = true;
  installPhase = ''
    mkdir -p "$out/bin" "$out/libexec/llama" "$out/share/licenses/$pname"
    cp -a llama-server libllama-server-impl.so libllama-common.so* libllama.so* libmtmd.so* \
      libggml.so* libggml-base.so* libggml-cpu-*.so libggml-cuda.so "$out/libexec/llama/"
    ln -s ../libexec/llama/llama-server "$out/bin/llama-server"
    cp LICENSE "$out/share/licenses/$pname/"
  '';
  prependRunpaths = [ "$out/libexec/llama" ];
  meta = {
    description = "Pinned CUDA 12.8 llama.cpp inference server";
    license = lib.licenses.mit;
    platforms = [ "x86_64-linux" ];
    mainProgram = "llama-server";
  };
}
