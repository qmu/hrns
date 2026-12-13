# Legacy Python pipeline evaluation image

`docker build -t hrns-pipeline-tools-legacy eval/legacy_pipeline_image` rebuilds
the historical Python image for evaluation replay. The image has no credentials;
credentialed actions went through the native parent secret broker. Frozen plans
refer to the original `fleet/images/pipeline/` path in their source revision.

Current product examples use `fleet/images/native-tools/`, which has no Python.
This directory is evaluation material and is not included in the Full bundle.
