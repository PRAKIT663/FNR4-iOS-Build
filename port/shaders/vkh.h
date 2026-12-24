#pragma once
#define VK_NO_PROTOTYPES
#include <vulkan/vulkan.h>
#include <dlfcn.h>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#include <string>
#define FN_I(X) X(vkCreateDevice) X(vkEnumeratePhysicalDevices) X(vkGetPhysicalDeviceMemoryProperties) X(vkGetPhysicalDeviceProperties) X(vkGetDeviceProcAddr) X(vkGetPhysicalDeviceFeatures)
#define FN_D(X) X(vkGetDeviceQueue) X(vkCreateBuffer) X(vkGetBufferMemoryRequirements) X(vkAllocateMemory) X(vkBindBufferMemory) X(vkMapMemory) X(vkCreateImage) X(vkGetImageMemoryRequirements) X(vkBindImageMemory) X(vkCreateImageView) X(vkDestroyImageView) X(vkDestroyImage) X(vkFreeMemory) X(vkCreateSampler) X(vkDestroySampler) X(vkCreateDescriptorSetLayout) X(vkDestroyDescriptorSetLayout) X(vkCreateDescriptorPool) X(vkDestroyDescriptorPool) X(vkAllocateDescriptorSets) X(vkUpdateDescriptorSets) X(vkCreatePipelineLayout) X(vkDestroyPipelineLayout) X(vkCreateShaderModule) X(vkDestroyShaderModule) X(vkCreateComputePipelines) X(vkDestroyPipeline) X(vkCreateCommandPool) X(vkAllocateCommandBuffers) X(vkBeginCommandBuffer) X(vkEndCommandBuffer) X(vkResetCommandPool) X(vkCmdPipelineBarrier) X(vkCmdBindPipeline) X(vkCmdBindDescriptorSets) X(vkCmdPushConstants) X(vkCmdDispatch) X(vkCmdCopyImage) X(vkCmdCopyBufferToImage) X(vkCmdCopyImageToBuffer) X(vkCmdClearColorImage) X(vkQueueSubmit) X(vkQueueWaitIdle) X(vkDeviceWaitIdle)
struct Dfn {
#define D(n) PFN_##n n;
FN_D(D)
#undef D
};
struct Vk { VkInstance inst; VkPhysicalDevice pd; VkDevice dev; VkQueue q; VkCommandPool cp; VkCommandBuffer cb; VkPhysicalDeviceMemoryProperties mp; Dfn f;
#define D(n) PFN_##n n;
FN_I(D)
#undef D
 void init(){ void*l=dlopen("libvulkan.so.1",RTLD_NOW); auto g=(PFN_vkGetInstanceProcAddr)dlsym(l,"vkGetInstanceProcAddr"); auto ci=(PFN_vkCreateInstance)g(0,"vkCreateInstance");
  VkApplicationInfo ai{VK_STRUCTURE_TYPE_APPLICATION_INFO}; ai.apiVersion=VK_API_VERSION_1_1; VkInstanceCreateInfo ic{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO}; ic.pApplicationInfo=&ai; if(ci(&ic,0,&inst)){puts("no instance");exit(1);}
#define D(n) n=(PFN_##n)g(inst,#n);
FN_I(D)
#undef D
  uint32_t n=1; vkEnumeratePhysicalDevices(inst,&n,&pd); VkPhysicalDeviceProperties p; vkGetPhysicalDeviceProperties(pd,&p); printf("device %s\n",p.deviceName); vkGetPhysicalDeviceMemoryProperties(pd,&mp);
  float pr=1; VkDeviceQueueCreateInfo qi{VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO}; qi.queueCount=1; qi.pQueuePriorities=&pr; VkPhysicalDeviceFeatures fe; vkGetPhysicalDeviceFeatures(pd,&fe); VkDeviceCreateInfo di{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO}; di.queueCreateInfoCount=1; di.pQueueCreateInfos=&qi; di.pEnabledFeatures=&fe; vkCreateDevice(pd,&di,0,&dev);
#define D(n) f.n=(PFN_##n)vkGetDeviceProcAddr(dev,#n);
FN_D(D)
#undef D
  f.vkGetDeviceQueue(dev,0,0,&q); VkCommandPoolCreateInfo pi{VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO}; f.vkCreateCommandPool(dev,&pi,0,&cp); VkCommandBufferAllocateInfo ca{VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO}; ca.commandPool=cp; ca.commandBufferCount=1; f.vkAllocateCommandBuffers(dev,&ca,&cb); }
 void begin(){ f.vkResetCommandPool(dev,cp,0); VkCommandBufferBeginInfo b{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO}; f.vkBeginCommandBuffer(cb,&b);} 
 void submit(){ f.vkEndCommandBuffer(cb); VkSubmitInfo s{VK_STRUCTURE_TYPE_SUBMIT_INFO}; s.commandBufferCount=1; s.pCommandBuffers=&cb; if(f.vkQueueSubmit(q,1,&s,0)) puts("submit fail"); f.vkQueueWaitIdle(q);} 
 uint32_t mem(uint32_t bits,VkMemoryPropertyFlags w){ for(uint32_t i=0;i<mp.memoryTypeCount;i++) if((bits>>i&1)&&(mp.memoryTypes[i].propertyFlags&w)==w) return i; return ~0u; }
 VkBuffer buf(size_t s,void**m){ VkBufferCreateInfo b{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO}; b.size=s; b.usage=VK_BUFFER_USAGE_STORAGE_BUFFER_BIT|VK_BUFFER_USAGE_TRANSFER_SRC_BIT|VK_BUFFER_USAGE_TRANSFER_DST_BIT; VkBuffer o; f.vkCreateBuffer(dev,&b,0,&o); VkMemoryRequirements r; f.vkGetBufferMemoryRequirements(dev,o,&r); VkMemoryAllocateInfo a{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO}; a.allocationSize=r.size; a.memoryTypeIndex=mem(r.memoryTypeBits,6); VkDeviceMemory d; f.vkAllocateMemory(dev,&a,0,&d); f.vkBindBufferMemory(dev,o,d,0); f.vkMapMemory(dev,d,0,s,0,m); return o; }
};
